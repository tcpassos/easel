"""Where an installed file came from, for the files `install_file` downloaded.

A file from Civitai is one version of a model there. Its version id is kept in a small
file in the data directory, like `choices.py`, so a render can say which Civitai
resources it used (see `render/pnginfo.py`). The file's size is kept with it: a file of
the same name and another size is a different file, and its record no longer applies.
"""
from __future__ import annotations

import json
from pathlib import Path

FILE_NAME = "sources.json"


def _key(folder: str, name: str) -> str:
    return f"{folder}/{name.replace(chr(92), '/')}"


def _read(data_dir: Path) -> dict:
    path = data_dir / FILE_NAME
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def record(data_dir: Path, folder: str, name: str, *, civitai_version: int, size: int) -> None:
    """Remember that `folder/name` is the Civitai model version `civitai_version`."""
    data = _read(data_dir)
    data[_key(folder, name)] = {"civitai_version": int(civitai_version), "size": int(size)}
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / FILE_NAME).write_text(json.dumps(data, indent=2), encoding="utf-8")


def civitai_version(data_dir: Path, folder: str, name: str, *,
                    models_dir: Path | None = None) -> int | None:
    """The Civitai version id recorded for `folder/name`, or None.

    With `models_dir` (ComfyUI's models folder on a shared disk), a file that is there
    with another size than the recorded one gets None.
    """
    entry = _read(data_dir).get(_key(folder, name))
    if not isinstance(entry, dict) or not isinstance(entry.get("civitai_version"), int):
        return None
    if models_dir is not None:
        path = models_dir / folder / name
        try:
            if path.is_file() and path.stat().st_size != entry.get("size"):
                return None
        except OSError:
            pass
    return entry["civitai_version"]
