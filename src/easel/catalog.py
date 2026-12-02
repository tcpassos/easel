"""The catalog of shipped model packages: `models/index.json`.

A tool that lets a person choose a package (comfyforge's editor) reads this one file
instead of walking the folders and parsing YAML. It is generated from each package's
`model.yaml` and comfyforge config, never edited by hand:

    python -m easel.catalog

A test fails when the file is out of date.
"""
from __future__ import annotations

import json
from pathlib import Path

from easel.modelpkg import list_packages, load_package

INDEX_FILE = "index.json"


def build_index(models_dir: Path) -> dict:
    packages = []
    for name in list_packages(models_dir):
        pkg = load_package(models_dir / name)
        entry: dict = {
            "name": pkg.name,
            "title": pkg.title or pkg.name,
            "description": pkg.description or "",
            "status": pkg.status,
            "operations": sorted(pkg.operations),
            "library": sorted(pkg.library),
            "vocabulary": pkg.vocabulary,
        }
        req = pkg.requirements
        if req:
            entry["requirements"] = {
                "min_vram_gb": req.min_vram_gb,
                "container_disk_gb": req.container_disk_gb,
                "volume_gb": req.volume_gb,
            }
            if req.comfyforge_config:
                entry["config"] = json.loads(
                    (pkg.root / req.comfyforge_config).read_text(encoding="utf-8"))
        packages.append(entry)
    return {"schemaVersion": 1, "packages": packages}


def render_index(models_dir: Path) -> str:
    return json.dumps(build_index(models_dir), indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    models_dir = Path(__file__).resolve().parents[2] / "models"
    (models_dir / INDEX_FILE).write_text(render_index(models_dir), encoding="utf-8", newline="\n")
    print(f"wrote {models_dir / INDEX_FILE}")


if __name__ == "__main__":
    main()
