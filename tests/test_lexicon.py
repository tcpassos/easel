"""The shipped lexicon data and the scripts that build it."""
from __future__ import annotations

import importlib.util
import json
import re

import pytest

from easel import server, vocab
from easel.modelpkg import list_packages, load_package
from easel.settings import PROJECT_ROOT

VOCAB_DIR = PROJECT_ROOT / "vocabularies"
DANBOORU = VOCAB_DIR / "danbooru"


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, PROJECT_ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def taxonomy():
    return json.loads((DANBOORU / "taxonomy.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def danbooru():
    return vocab.load(VOCAB_DIR, "danbooru")


# --------------------------------------------------------------------------- #
# shipped data
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("tag, kind", [
    ("backlighting", "lighting"), ("sunbeam", "lighting"),     # were filed under framing / nothing
    ("cowboy shot", "framing"), ("sitting", "pose"), ("hug from behind", "pose"),
    ("long hair", "appearance"), ("green eyes", "appearance"), ("pointy ears", "appearance"),
    ("tail", "appearance"),                                    # was filed under a sexual kind
    ("capelet", "garment"), ("dress", "garment"),
])
def test_kind_sentinels(taxonomy, tag, kind):
    assert taxonomy[tag]["kind"] == kind


def test_gazes_and_expressions_are_not_appearance(taxonomy):
    for tag in ("looking at another", "closed eyes", "hair over breasts"):
        assert taxonomy.get(tag, {}).get("kind") != "appearance"


def test_no_appearance_tag_is_flagged_explicit(taxonomy):
    assert [t for t, e in taxonomy.items() if e["kind"] == "appearance" and e.get("explicit")] == []


def test_only_public_kinds_are_offered_as_search_filters(danbooru):
    assert danbooru.filters() == ["appearance", "background", "character", "framing", "garment",
                                  "general", "lighting", "pose", "series"]


def test_search_tags_refuses_a_kind_that_is_not_public(monkeypatch, tmp_path):
    monkeypatch.setenv("EASEL_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(server, "_settings", None)
    monkeypatch.setattr(server, "_package", None)
    for hidden in ("act", "exposure"):
        report = json.loads(server.search_tags("on", kind=hidden))
        assert report["status"] == "error"
        offered = [k.strip() for k in report["error"].split("Use one of:")[1].split(",")]
        assert hidden not in offered and "appearance" in offered
    assert "appearance" in server.get_guide()


def test_character_entries_hold_only_appearance_and_ordinary_clothing(taxonomy):
    characters = json.loads((DANBOORU / "characters.json").read_text(encoding="utf-8"))
    assert characters, "characters.json is empty"
    for name, entry in characters.items():
        assert set(entry) <= {"series", "count", "appearance", "outfit", "sample"}, name
        assert entry["sample"] >= 20, name
        for tag in entry["appearance"]:
            info = taxonomy[tag]
            assert info["kind"] == "appearance" and not info.get("explicit"), (name, tag)
        for tag in entry["outfit"]:
            info = taxonomy[tag]
            assert info["kind"] == "garment" and not info.get("explicit"), (name, tag)
            assert info["group"] != "sexual_attire", (name, tag)


def test_check_returns_what_a_character_looks_like(danbooru):
    result = danbooru.check("Frieren")
    assert result["character"]["series"] == "sousou no frieren"
    assert {"white hair", "pointy ears"} <= set(result["character"]["appearance"])
    assert "character" not in danbooru.check("sitting")


@pytest.mark.parametrize("name", list_packages(PROJECT_ROOT / "models"))
def test_vocabulary_lists_in_the_guide_are_real_tags(name):
    """Every backticked tag in a guide section titled "... vocabulary" must exist."""
    pkg = load_package(PROJECT_ROOT / "models" / name)
    if not pkg.vocabulary:
        pytest.skip("prose-only model")
    vocabulary = vocab.load(VOCAB_DIR, pkg.vocabulary)
    sections = re.findall(r"^## [^\n]*vocabulary\n(.*?)(?=^## |\Z)", pkg.guide, flags=re.DOTALL | re.MULTILINE)
    assert sections, "the guide has no vocabulary section"
    tags = [tag for section in sections for tag in re.findall(r"`([^`]+)`", section)]
    assert len(tags) > 20
    assert [t for t in tags if vocabulary.check(t)["status"] != "ok"] == []


# --------------------------------------------------------------------------- #
# build_taxonomy
# --------------------------------------------------------------------------- #

_PAGE = """h4. Intro
[expand=Table of Contents]
* [[not a tag]]
[/expand]
* [[wings]]
h5. [[Smile]]s
* [[grin]] and [[smirk]]
* [[tag group:other]]
h5. Related tag groups
* [[ignored]]
"""


def test_parse_reads_every_link_and_cleans_headers():
    module = _script("build_taxonomy")
    assert module.parse(_PAGE) == [("wings", "intro"), ("grin", "smiles"), ("smirk", "smiles")]


def test_build_first_listing_sets_the_kind_and_sexual_pages_only_flag(monkeypatch):
    module = _script("build_taxonomy")
    monkeypatch.setattr(module, "PAGES", [
        ("looks", "appearance", False, ["colors"]),
        ("clothes", "garment", False, module.ALL),
        ("adult", "act", True, module.ALL),
    ])
    monkeypatch.setattr(module, "CURATED", {})
    monkeypatch.setattr(module, "NOT_EXPLICIT", {"tail"})
    taxonomy = module.build({
        "looks": "h4. Colors\n* [[red hair]]\n* [[tail]]\nh4. Actions\n* [[hair pull]]\n",
        "clothes": "h4. Tops\n* [[shirt]]\n* [[red hair]]\n",
        "adult": "h4. Things\n* [[shirt]]\n* [[tail]]\n* [[only here]]\n",
    })
    assert taxonomy["red hair"]["kind"] == "appearance"          # first listing wins
    assert "hair pull" not in taxonomy                           # subsection not accepted
    assert taxonomy["shirt"] == {"kind": "garment", "group": "clothes", "slot": "tops",
                                 "explicit": True}
    assert "explicit" not in taxonomy["tail"]                    # mentioned in passing
    assert taxonomy["only here"]["kind"] == "act" and taxonomy["only here"]["explicit"]


# --------------------------------------------------------------------------- #
# build_characters
# --------------------------------------------------------------------------- #

_TAXONOMY = {
    "white hair": {"kind": "appearance", "slot": "specific colors"},
    "grey hair": {"kind": "appearance", "slot": "specific colors"},
    "pointy ears": {"kind": "appearance", "slot": "other ears"},
    "capelet": {"kind": "garment", "group": "attire"},
    "lingerie": {"kind": "garment", "group": "sexual_attire", "explicit": True},
    "bare skin": {"kind": "exposure", "group": "nudity", "explicit": True},
}


def _post(general: str, character: str = "hero", series: str = "saga"):
    return {"tag_string_general": general, "tag_string_character": character,
            "tag_string_copyright": series}


def test_describe_keeps_majority_traits_and_one_value_per_exclusive_slot():
    module = _script("build_characters")
    posts = ([_post("1girl white_hair pointy_ears capelet")] * 12
             + [_post("1girl grey_hair pointy_ears")] * 8)
    entry = module.describe("hero", posts, _TAXONOMY)
    assert entry == {"series": "saga", "count": "1girl",
                     "appearance": ["pointy ears", "white hair"], "outfit": ["capelet"],
                     "sample": 20}


def test_describe_never_returns_explicit_or_unclassified_tags():
    module = _script("build_characters")
    posts = [_post("1girl lingerie bare_skin large_breasts loli white_hair")] * 30
    entry = module.describe("hero", posts, _TAXONOMY)
    assert entry["appearance"] == ["white hair"] and entry["outfit"] == []


def test_describe_drops_posts_with_someone_else_but_accepts_a_variant_tag():
    module = _script("build_characters")
    solo = [_post("1girl white_hair", character="hero hero_(armor)")] * 25
    crowd = [_post("1girl grey_hair", character="hero hero_(armor) rival")] * 10
    entry = module.describe("hero", solo + crowd, _TAXONOMY)
    assert entry["sample"] == 25 and entry["appearance"] == ["white hair"]


def test_describe_refuses_a_sample_too_small_to_trust():
    module = _script("build_characters")
    assert module.describe("hero", [_post("1girl white_hair")] * 19, _TAXONOMY) is None


def test_dump_columns_are_split_on_commas_only():
    module = _script("build_characters")
    assert module._tags("hatsune miku") == ["hatsune miku"]
    assert module._tags("1girl, long_hair,  sousou no frieren ") == [
        "1girl", "long hair", "sousou no frieren"]
    assert module._tags(None) == []


def test_character_names_are_clean_index_tags(danbooru):
    characters = json.loads((DANBOORU / "characters.json").read_text(encoding="utf-8"))
    assert len(characters) > 5000
    assert [n for n in characters if n != n.strip() or danbooru.tags.get(n, ("",))[0] != "character"] == []
