"""One generation, end to end: fill the slots, submit, wait, download, save.

A generation is split in two steps so a slow render never has to fit inside one
tool call: `start` submits and returns immediately-resumable state; `finish` waits
up to a budget and can be called again. State is a JSON sidecar per generation, so
a generation survives a server restart and can be re-rendered later from its inputs.
"""
from __future__ import annotations

import json
import random
import secrets
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from easel.modelpkg import ModelPackage, PackageError
from easel.render import slots
from easel.render.client import (
    ComfyClient,
    ComfyExecutionFailed,
    ComfyTimeout,
    images_of,
)

OPERATION = "generate"


class RenderInputError(ValueError):
    """The caller asked for something the active model package does not allow."""


class Generation(BaseModel):
    id: str
    model: str
    operation: str = OPERATION
    status: str  # "running" | "done" | "failed"
    prompt_id: str
    prompt: str
    negative_prompt: str | None = None
    #: The model-agnostic scene sheet this prompt was written from, kept so a later
    #: "same scene, different angle" can start from intent rather than from tags.
    scene: str | None = None
    seed: int
    size: str
    width: int
    height: int
    params: dict[str, Any] = Field(default_factory=dict)
    images: list[str] = Field(default_factory=list)  # absolute paths
    error: str | None = None
    created_at: float = Field(default_factory=time.time)


def random_seed() -> int:
    """A fresh seed in the classic 32-bit range: below every common seed widget's max
    (some cap far under 2**63) and still ~4.3 billion values."""
    return random.randint(0, 2**32 - 1)


def new_generation_id() -> str:
    """Sortable by creation time, unique enough for one machine."""
    return f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"


def build_graph(pkg: ModelPackage, *, prompt: str, negative_prompt: str | None = None,
                seed: int, size: str | None = None,
                params: dict[str, Any] | None = None) -> tuple[dict, dict[str, Any]]:
    """A ready-to-submit copy of the package's `generate` workflow with every slot filled.

    Returns (graph, resolved) where `resolved` records what was actually used: the size
    name, width/height and the full param set including defaults."""
    op = pkg.operation(OPERATION)
    if not prompt or not prompt.strip():
        raise RenderInputError("prompt is empty")
    if negative_prompt and not pkg.negative:
        raise RenderInputError(f"model '{pkg.name}' does not take a negative prompt")

    size_name = size or next(iter(op.sizes))
    if size_name not in op.sizes:
        raise RenderInputError(f"unknown size '{size_name}'. Allowed: {', '.join(op.sizes)}")
    width, height = op.sizes[size_name]

    given = params or {}
    unknown = sorted(set(given) - set(op.params))
    if unknown:
        allowed = ", ".join(sorted(op.params)) or "none"
        raise RenderInputError(f"unknown param(s): {', '.join(unknown)}. Allowed: {allowed}")
    resolved_params: dict[str, Any] = {}
    for name, spec in op.params.items():
        try:
            resolved_params[name] = spec.coerce(given[name]) if name in given else spec.default
        except ValueError as exc:
            raise RenderInputError(f"param '{name}': {exc}") from None

    graph = pkg.graph(OPERATION)
    values: dict[str, Any] = {"positive": prompt, "seed": int(seed), "width": width, "height": height}
    if pkg.negative:
        values["negative"] = negative_prompt or ""
    try:
        for name, value in values.items():
            slots.apply(graph, slots.resolve(graph, name, op.slots[name]), value)
        for name, value in resolved_params.items():
            slots.apply(graph, slots.resolve(graph, f"params.{name}", op.params[name].slot), value)
    except slots.SlotError as exc:  # unreachable for a loaded package; kept as a guard
        raise PackageError(str(exc)) from None
    return graph, {"size": size_name, "width": width, "height": height, "params": resolved_params}


def _sidecar(generations_dir: Path, generation_id: str) -> Path:
    return generations_dir / f"{generation_id}.json"


def save_generation(generations_dir: Path, gen: Generation) -> None:
    generations_dir.mkdir(parents=True, exist_ok=True)
    _sidecar(generations_dir, gen.id).write_text(gen.model_dump_json(indent=2), encoding="utf-8")


def load_generation(generations_dir: Path, generation_id: str) -> Generation | None:
    # The id is caller-supplied: accept only the shape we generate, never a path.
    if not generation_id or any(c in generation_id for c in "/\\.:"):
        return None
    path = _sidecar(generations_dir, generation_id)
    if not path.is_file():
        return None
    return Generation.model_validate(json.loads(path.read_text(encoding="utf-8")))


async def start(client: ComfyClient, pkg: ModelPackage, generations_dir: Path, *, prompt: str,
                negative_prompt: str | None = None, seed: int | None = None,
                size: str | None = None, params: dict[str, Any] | None = None,
                scene: str | None = None) -> Generation:
    """Submit a generation to ComfyUI and persist it as "running"."""
    used_seed = random_seed() if seed is None else int(seed)
    graph, resolved = build_graph(pkg, prompt=prompt, negative_prompt=negative_prompt,
                                  seed=used_seed, size=size, params=params)
    ui_workflow = pkg.ui_workflows.get(OPERATION)
    prompt_id = await client.submit(
        graph, extra_pnginfo={"workflow": ui_workflow} if ui_workflow else None)
    gen = Generation(
        id=new_generation_id(), model=pkg.name, status="running", prompt_id=prompt_id,
        prompt=prompt, negative_prompt=(negative_prompt or "") if pkg.negative else None,
        scene=(scene or "").strip() or None,
        seed=used_seed, size=resolved["size"], width=resolved["width"],
        height=resolved["height"], params=resolved["params"])
    save_generation(generations_dir, gen)
    return gen


_NO_IMAGE = (
    "ComfyUI finished but reported no image. Either it reused a cached result (same prompt, "
    "seed and params as the previous run — change one of them), or the workflow's output node "
    "does not report its images to /history (use a SaveImage node as the output).")


async def finish(client: ComfyClient, gen: Generation, generations_dir: Path, images_dir: Path,
                 *, timeout: float, poll: float = 1.0) -> Generation:
    """Wait up to `timeout` seconds for a running generation and collect its images.

    Returns the generation unchanged (still "running") if the budget runs out — call again
    to keep waiting. A finished or failed generation is returned as-is."""
    if gen.status != "running":
        return gen
    try:
        entry = await client.wait(gen.prompt_id, timeout=timeout, poll=poll)
    except ComfyTimeout:
        return gen
    except ComfyExecutionFailed as exc:
        gen.status, gen.error = "failed", str(exc)
        save_generation(generations_dir, gen)
        return gen

    refs = images_of(entry)
    if not refs:
        gen.status, gen.error = "failed", _NO_IMAGE
        save_generation(generations_dir, gen)
        return gen

    images_dir.mkdir(parents=True, exist_ok=True)
    for index, ref in enumerate(refs):
        data = await client.download(ref)
        suffix = Path(ref["filename"]).suffix.lower() or ".png"
        name = f"{gen.id}{suffix}" if index == 0 else f"{gen.id}_{index}{suffix}"
        target = images_dir / name
        target.write_bytes(data)
        gen.images.append(str(target))
    gen.status = "done"
    save_generation(generations_dir, gen)
    return gen
