"""Build `vocabularies/danbooru/characters.json`: what each character looks like.

For a character tag, sample recent posts from the public Danbooru API and keep the
appearance and clothing tags that most of them share. `check_tags` returns the entry
for a character, so the agent describes them from data instead of from memory.

What goes in is restricted on purpose, and none of it is configurable:

  - Only posts tagged `solo` and rated general are sampled, and a post that names
    another character is dropped. Without this, a companion's hair colour shows up as
    the character's own, and the sample carries tags that have no place in a
    description of what someone looks like.
  - Only tags the taxonomy classes as `appearance` (hair, eyes, ears, skin, wings,
    tail, horns) or as ordinary `garment` are kept, and never one flagged explicit.
    Body shape, age and anything from the sexual wiki pages cannot appear.

Because the file is generated ahead of time and committed, every entry can be read in
a diff before it ships.

There are two sources, with the same rules:

  --dump DIR   a local copy of a Danbooru tag dump in parquet (one row per post, with
               `rating`, `general`, `character`, `copyright` columns), such as the CC0
               dataset isek-ai/danbooru-tags-2024. Every character in the index is
               computed from all of its posts, with no network at all.
  (default)    the public Danbooru API: the 100 most recent posts of each character
               named, one request per second. Use it with --resume for characters the
               dump is too old to contain.

Whatever the dump holds, only its general-rated rows are read.

Usage:
    uv run --with duckdb python scripts/build_characters.py --dump data/datasets/danbooru-tags-2024-sfw
    uv run python scripts/build_characters.py --top 3000 --resume
    uv run python scripts/build_characters.py "frieren" "fern (sousou no frieren)"
"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB = ROOT / "vocabularies" / "danbooru"
OUT = VOCAB / "characters.json"
API = "https://danbooru.donmai.us/posts.json"
USER_AGENT = "tag-taxonomy-builder/1.0"

SAMPLE = 100           # posts requested per character
MIN_POSTS = 20         # fewer usable posts than this: no entry, the numbers mean nothing
APPEARANCE_AT = 0.50   # a trait most pictures share
EXCLUSIVE_AT = 0.40    # the winner of an either-or slot (one hair colour, one eye colour)
OUTFIT_AT = 0.25       # clothing varies more; this is "usually seen in"
MAX_OUTFIT = 6
SERIES_AT = 0.50
VARIANT_AT = 0.60      # a second character tag this common is the same character

#: Slots where a character has one value, so only the most common is kept.
EXCLUSIVE_SLOTS = {"specific colors", "individual colors of the iris", "length and volume"}
GARMENT_GROUPS = {"attire", "headwear", "legwear", "eyewear", "curated"}
COUNT_TAGS = ("1girl", "1boy", "1other")


def spaced(tag: str) -> str:
    return tag.replace("_", " ")


def fetch_posts(character: str) -> list[dict]:
    query = urllib.parse.urlencode({
        "tags": f"{character.replace(' ', '_')} solo rating:general",
        "limit": SAMPLE,
        "only": "tag_string_general,tag_string_character,tag_string_copyright",
    })
    request = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def describe(character: str, posts: list[dict], taxonomy: dict[str, dict]) -> dict | None:
    """The entry for one character from a list of posts, or None when the sample is too
    small to trust."""
    # Some characters always carry a second tag for the same person (a class name, a
    # form). A tag present in most of the sample is such a variant; any other second
    # character tag means someone else is in the picture, and that post is dropped.
    named = [set((p.get("tag_string_character") or "").split()) for p in posts]
    seen: Counter[str] = Counter(tag for tags in named for tag in tags)
    variants = {tag for tag, hits in seen.items() if posts and hits / len(posts) >= VARIANT_AT}
    general: Counter[str] = Counter()
    series: Counter[str] = Counter()
    total = 0
    for post, tags in zip(posts, named, strict=True):
        if not tags or not tags <= variants:
            continue
        total += 1
        general.update(spaced(t) for t in set((post.get("tag_string_general") or "").split()))
        series.update(spaced(t) for t in set((post.get("tag_string_copyright") or "").split()))
    return summarize(general, series, total, taxonomy)


def summarize(general: Counter[str], series: Counter[str], total: int,
              taxonomy: dict[str, dict]) -> dict | None:
    """Turn tag tallies over `total` posts of a character alone into an entry. Only
    appearance tags and ordinary clothing can come out, whatever the tallies hold."""
    if total < MIN_POSTS:
        return None
    appearance: list[tuple[float, str]] = []
    best_in_slot: dict[str, tuple[float, str]] = {}
    outfit: list[tuple[float, str]] = []
    for tag, hits in general.items():
        entry = taxonomy.get(tag)
        if not entry or entry.get("explicit"):
            continue
        share = hits / total
        if entry["kind"] == "appearance":
            slot = entry.get("slot", "")
            if slot in EXCLUSIVE_SLOTS:
                if share >= EXCLUSIVE_AT and share > best_in_slot.get(slot, (0.0, ""))[0]:
                    best_in_slot[slot] = (share, tag)
            elif share >= APPEARANCE_AT:
                appearance.append((share, tag))
        elif (entry["kind"] == "garment" and entry.get("group") in GARMENT_GROUPS
              and share >= OUTFIT_AT):
            outfit.append((share, tag))
    appearance.extend(best_in_slot.values())

    result: dict = {}
    top_series = series.most_common(1)
    if top_series and top_series[0][1] / total >= SERIES_AT:
        result["series"] = top_series[0][0]
    counts = [(general[tag], tag) for tag in COUNT_TAGS if general[tag]]
    if counts:
        result["count"] = max(counts)[1]
    result["appearance"] = [tag for _, tag in sorted(appearance, reverse=True)]
    result["outfit"] = [tag for _, tag in sorted(outfit, reverse=True)[:MAX_OUTFIT]]
    result["sample"] = total
    return result


def _tags(field: str | None) -> list[str]:
    """Tags of one dump column. The dump separates tags with commas and writes them
    with spaces, so a lone `hatsune miku` must not be split in two."""
    return [" ".join(part.replace("_", " ").split())
            for part in (field or "").split(",") if part.strip()]


def from_dump(dump_dir: Path, wanted: set[str], taxonomy: dict[str, dict]) -> dict[str, dict]:
    """Entries for every wanted character, from all of their posts in a parquet dump."""
    import duckdb  # build-time only: `uv run --with duckdb`

    files = sorted(str(p) for p in dump_dir.glob("*.parquet"))
    if not files:
        raise SystemExit(f"no parquet files in {dump_dir}")
    relevant = {tag for tag, e in taxonomy.items()
                if not e.get("explicit") and e["kind"] in ("appearance", "garment")}
    relevant.update(COUNT_TAGS)
    cursor = duckdb.connect().execute(
        "select general, character, copyright from read_parquet(?) "
        "where rating = 'g' and character is not null and character <> ''", [files])
    rows: list[tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = []
    while batch := cursor.fetchmany(50_000):
        for general, character, copyright_ in batch:
            tags = _tags(general)
            if "solo" not in tags:
                continue
            characters = tuple(_tags(character))
            if any(c in wanted for c in characters):
                rows.append((characters, tuple(t for t in tags if t in relevant),
                             tuple(_tags(copyright_))))
    print(f"{len(rows)} solo, general-rated posts of indexed characters")

    posts_of: Counter[str] = Counter()
    together: dict[str, Counter[str]] = {}
    for characters, _, _ in rows:
        for name in characters:
            if name in wanted:
                posts_of[name] += 1
                together.setdefault(name, Counter()).update(c for c in characters if c != name)
    variants = {name: {name} | {other for other, hits in together[name].items()
                                if hits / posts_of[name] >= VARIANT_AT}
                for name in posts_of}

    general_of: dict[str, Counter[str]] = {}
    series_of: dict[str, Counter[str]] = {}
    alone_of: Counter[str] = Counter()
    for characters, tags, series in rows:
        for name in characters:
            if name in wanted and set(characters) <= variants[name]:
                alone_of[name] += 1
                general_of.setdefault(name, Counter()).update(set(tags))
                series_of.setdefault(name, Counter()).update(set(series))
    entries: dict[str, dict] = {}
    for name, total in alone_of.items():
        entry = summarize(general_of[name], series_of[name], total, taxonomy)
        if entry is not None:
            entries[name] = entry
    return entries


def main() -> None:
    args = sys.argv[1:]
    taxonomy = json.loads((VOCAB / "taxonomy.json").read_text(encoding="utf-8"))
    index = json.loads((VOCAB / "tags.json").read_text(encoding="utf-8"))["tags"]
    skip = {args[i + 1] for i, a in enumerate(args[:-1]) if a in ("--top", "--dump")}
    names = [a.strip() for a in args if not a.startswith("--") and a not in skip]
    if "--top" in args:
        top = int(args[args.index("--top") + 1])
        ranked = sorted((t for t in index if t[1] == 4), key=lambda t: -t[2])
        names += [spaced(t[0]) for t in ranked[:top]]
    existing: dict[str, dict] = {}
    if OUT.is_file():
        existing = json.loads(OUT.read_text(encoding="utf-8"))
    if "--dump" in args:
        dump_dir = Path(args[args.index("--dump") + 1])
        wanted = {spaced(t[0]) for t in index if t[1] == 4}
        entries = from_dump(dump_dir, wanted, taxonomy)
        if "--resume" in args:  # keep what is already there, add only what is missing
            entries = {**entries, **existing}
        OUT.write_text(json.dumps(entries, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                       encoding="utf-8")
        print(f"{len(entries)} of {len(wanted)} indexed characters -> {OUT}")
        return
    done = 0
    for name in dict.fromkeys(names):
        if "--resume" in args and name in existing:
            continue
        try:
            entry = describe(name, fetch_posts(name), taxonomy)
        except Exception as exc:  # noqa: BLE001 - one failure must not lose the batch
            print(f"{name}: failed ({exc})", file=sys.stderr)
            time.sleep(5)
            continue
        if entry is None:
            existing.pop(name, None)
            print(f"{name}: too few solo, general-rated posts; no entry")
        else:
            existing[name] = entry
            print(f"{name}: {entry}")
        done += 1
        if done % 25 == 0:
            OUT.write_text(json.dumps(existing, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                           encoding="utf-8")
        time.sleep(1.0)
    OUT.write_text(json.dumps(existing, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(f"{len(existing)} characters -> {OUT}")


if __name__ == "__main__":
    main()
