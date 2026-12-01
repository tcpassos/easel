"""Tag vocabularies: lookups, search, and the two tools that expose them."""
from __future__ import annotations

import json

import pytest

from easel import server, vocab
from easel.modelpkg import list_packages, load_package
from easel.settings import PROJECT_ROOT

VOCAB_DIR = PROJECT_ROOT / "vocabularies"


@pytest.fixture(scope="module")
def danbooru():
    return vocab.load(VOCAB_DIR, "danbooru")


@pytest.mark.parametrize("raw, expected", [
    ("Ikari_Shinji", "ikari shinji"),
    ("  hug  from_behind ", "hug from behind"),
    ("(princess carry:2)", "princess carry"),
    ("(chibi:1.5)", "chibi"),
    ("fern (sousou no frieren)", "fern (sousou no frieren)"),   # brackets in a name stay
])
def test_normalize(raw, expected):
    assert vocab.normalize(raw) == expected


def test_known_tags_report_category_and_popularity(danbooru):
    shinji = danbooru.check("Ikari_Shinji")
    assert shinji["status"] == "ok" and shinji["category"] == "character" and shinji["posts"] > 0
    carry = danbooru.check("(princess carry:2)")
    assert carry["status"] == "ok" and carry["kind"] == "pose"
    assert danbooru.check("neon genesis evangelion")["category"] == "series"


def test_alias_points_at_the_canonical_tag(danbooru):
    alias, target = next(iter(danbooru.aliases.items()))
    result = danbooru.check(alias)
    assert result == {"input": alias, "status": "alias", "use": target}
    assert target in danbooru.tags


def test_misspelled_tag_gets_the_right_suggestion(danbooru):
    result = danbooru.check("shared umbrela")
    assert result["status"] == "not_found" and "shared umbrella" in result["suggestions"]


@pytest.mark.parametrize("tag", ["masterpiece", "best quality", "score_7", "safe", "@wlop",
                                 "year 2025", "absurdres"])
def test_quality_rating_and_artist_tags_are_not_judged(danbooru, tag):
    result = danbooru.check(tag)
    assert result["status"] == "not_checked" and "not in this index" in result["reason"]


def test_bare_word_that_is_also_a_character_points_at_the_qualified_name(danbooru):
    result = danbooru.check("fern")
    assert result["status"] == "ok" and result["category"] == "general"
    assert "fern (sousou no frieren)" in result["see_also"]


def test_search_matches_every_word_by_prefix(danbooru):
    assert danbooru.search("hug behind")[0]["tag"] == "hug from behind"
    assert danbooru.search("umbrella")[0]["tag"] == "umbrella"


@pytest.mark.parametrize("query, kind, expected", [
    ("sitting", "pose", "sitting"),
    ("from", "framing", "from behind"),
    ("fern", "character", "fern (sousou no frieren)"),
    ("frieren", "series", "sousou no frieren"),
])
def test_search_can_be_narrowed_by_kind(danbooru, query, kind, expected):
    hits = danbooru.search(query, kind=kind)
    assert hits[0]["tag"] == expected
    assert all(kind in (h["category"], h.get("kind")) for h in hits)


def test_search_falls_back_to_single_words(danbooru):
    tags = [h["tag"] for h in danbooru.search("reading book")]
    assert "book" in tags and "reading" in tags


def test_search_ignores_empty_and_one_letter_queries(danbooru):
    assert danbooru.search("") == [] and danbooru.search("a") == []


def test_missing_or_unsafe_vocabulary_name(tmp_path):
    with pytest.raises(vocab.VocabularyError, match="not found"):
        vocab.load(tmp_path, "nope")
    with pytest.raises(vocab.VocabularyError, match="not a vocabulary name"):
        vocab.load(tmp_path, "../danbooru")


@pytest.mark.parametrize("name", list_packages(PROJECT_ROOT / "models"))
def test_every_package_names_a_vocabulary_that_loads(name):
    pkg = load_package(PROJECT_ROOT / "models" / name)
    if pkg.vocabulary:
        assert len(vocab.load(VOCAB_DIR, pkg.vocabulary).tags) > 1000


# --------------------------------------------------------------------------- #
# the tools
# --------------------------------------------------------------------------- #

@pytest.fixture
def tools(monkeypatch, tmp_path):
    monkeypatch.setenv("EASEL_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(server, "_settings", None)
    monkeypatch.setattr(server, "_package", None)
    return server


def test_check_tags_tool_summarizes(tools):
    report = json.loads(tools.check_tags(["ikari shinji", "eva_01", "shared umbrela", "masterpiece"]))
    assert report["vocabulary"] == "danbooru"
    assert report["summary"] == {"ok": 2, "not_found": 1, "not_checked": 1}


def test_search_tags_tool_rejects_an_unknown_kind(tools):
    report = json.loads(tools.search_tags("hat", kind="weather"))
    assert report["status"] == "error" and "garment" in report["error"]
    assert json.loads(tools.search_tags("hat", kind="garment"))["results"]


def test_tag_tools_do_not_apply_to_a_prose_model(tools, monkeypatch):
    pkg = tools.package().model_copy(update={"vocabulary": None})
    monkeypatch.setattr(tools, "_package", pkg)
    for raw in (tools.check_tags(["1girl"]), tools.search_tags("hat")):
        report = json.loads(raw)
        assert report["status"] == "not_applicable" and "plain language" in report["reason"]


@pytest.mark.parametrize("name", list_packages(PROJECT_ROOT / "models"))
def test_guide_examples_only_use_tags_the_vocabulary_knows(name):
    """A guide teaches by example, so an invented tag in an example gets copied.

    Every comma-separated tag line inside the guide's code blocks must hold only tags
    that `check_tags` would accept (prose lines, which end in a full stop, are skipped).
    """
    import re

    pkg = load_package(PROJECT_ROOT / "models" / name)
    if not pkg.vocabulary:
        pytest.skip("prose-only model")
    vocabulary = vocab.load(VOCAB_DIR, pkg.vocabulary)
    invalid = []
    for block in re.findall(r"```\n(.*?)```", pkg.guide, flags=re.DOTALL):
        for line in block.splitlines():
            if "," not in line or line.rstrip().endswith(".") or "<" in line:
                continue
            for tag in line.split(","):
                result = vocabulary.check(tag.strip())
                if result["status"] in ("not_found", "alias"):
                    invalid.append((tag.strip(), result.get("use") or result.get("suggestions")))
    assert invalid == []
