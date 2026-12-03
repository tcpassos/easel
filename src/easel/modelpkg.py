"""Model packages — one folder per image model under `models/`.

A package is data: `model.yaml`, the workflow file(s) it names, and `guide.md`.
The YAML declares how the model's ComfyUI workflow takes its inputs (slots), which
values the caller may tune (params) and which sizes are allowed. The guide tells the
agent how to write a prompt for this model; it is the only place that knowledge lives. Nothing here is Anima-specific;
everything Anima-specific lives in `models/anima/`.

Only fields that something actually reads are part of the schema: easel itself, or
(for `title`, `description`, `status` and `requirements`) the tools that list the
packages for a person choosing one, such as comfyforge. Loading validates
the whole package against its workflow, so a broken package fails at startup
with a precise message instead of at render time.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from easel.render import library as library_mod
from easel.render import slots

#: The prompting guide every package ships, next to model.yaml.
GUIDE_FILE = "guide.md"

#: Slots every `generate` operation must declare.
REQUIRED_SLOTS = ("positive", "seed", "width", "height")


class PackageError(ValueError):
    """A model package that is missing, malformed, or inconsistent with its workflow."""


class ParamSpec(BaseModel):
    """A tunable value: where it enters the workflow and what it defaults to."""
    model_config = ConfigDict(extra="forbid")
    slot: Any
    default: int | float | str

    def coerce(self, value: Any) -> int | float | str:
        """Cast a caller-supplied value to the default's type (bool is never numeric)."""
        kind = type(self.default)
        if isinstance(value, bool) or (kind is not str and isinstance(value, str)):
            raise ValueError(f"expected {kind.__name__}, got {value!r}")
        return kind(value)


class Operation(BaseModel):
    """One workflow and the slots that drive it."""
    model_config = ConfigDict(extra="forbid")
    workflow: str
    #: Optional UI-format workflow, re-supplied as EXTRA_PNGINFO for nodes that read
    #: widgets from it at render time (e.g. WidgetToString) and crash without it.
    ui_workflow: str | None = None
    slots: dict[str, Any]
    params: dict[str, ParamSpec] = Field(default_factory=dict)
    #: Named allowed sizes -> [width, height]. The first entry is the default.
    sizes: dict[str, tuple[int, int]]

    @model_validator(mode="after")
    def _has_sizes(self) -> Operation:
        if not self.sizes:
            raise ValueError("at least one entry in 'sizes' is required")
        return self


class WireTarget(BaseModel):
    """A linked input a stack of loaders is spliced onto. `title` disambiguates."""
    model_config = ConfigDict(extra="forbid")
    class_type: str
    input: str
    title: str | None = None


class LoaderInsert(BaseModel):
    """One loader node per list item. Input names are the node's, not easel's."""
    model_config = ConfigDict(extra="forbid")
    class_type: str
    name_input: str
    strength_input: str
    model_input: str
    output: int = Field(ge=0, default=0)
    into: WireTarget


class LibraryEntry(BaseModel):
    """A ComfyUI model folder the agent may pick from.

    `param` is the render param that receives a chosen file. Without `insert`, that
    param is an existing workflow slot (a single filename). With `insert`, the param
    is a list of `{name, strength}` and the nodes exist only for that one render.
    """
    model_config = ConfigDict(extra="forbid")
    folder: str
    param: str
    strength_default: float = 1.0
    insert: LoaderInsert | None = None
    #: File name -> Civitai model version id, for files the package's own config
    #: installs (its default model). Files installed by `install_file` are recorded
    #: by easel itself. Used to link a generated image to its resources on Civitai.
    civitai_versions: dict[str, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _folder_is_one_segment(self) -> LibraryEntry:
        if not self.folder.isascii() or not all(c.isalnum() or c in "_-" for c in self.folder):
            raise ValueError(f"folder '{self.folder}' must be a single ComfyUI model-folder name")
        if not self.param:
            raise ValueError("param is required")
        return self


class Requirements(BaseModel):
    """What a machine needs to run this model. Read by whoever provisions one (the
    setup-environment skill), so it never has to guess sizes for a model."""
    model_config = ConfigDict(extra="forbid")
    min_vram_gb: int = Field(gt=0)
    container_disk_gb: int = Field(gt=0)
    volume_gb: int = Field(gt=0)
    #: A comfyforge config, next to model.yaml, listing the custom nodes and model
    #: files this package's workflows need.
    comfyforge_config: str | None = None


class Suggestion(BaseModel):
    """One starter prompt a chat can offer on an empty conversation."""
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1)
    detail: str = ""
    prompt: str = Field(min_length=1)


class ModelPackage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    #: Shown to a person choosing a package (comfyforge's editor, the README table).
    #: `title` is the model's display name; `description` is one sentence on what the
    #: chat can make with it. What the package can do is read from `operations`.
    title: str | None = None
    description: str | None = None
    #: `tested`: rendered end to end on a real ComfyUI. `experimental`: not yet.
    status: Literal["tested", "experimental"] = "experimental"
    #: Whether the model takes a negative prompt (requires a `negative` slot).
    negative: bool = False
    #: Name of the tag vocabulary this model was trained on (`danbooru`). Its tag
    #: tools are served by the mcp-danbooru server, not by easel. Omit it for a model
    #: prompted in plain language only.
    vocabulary: str | None = None
    operations: dict[str, Operation]
    requirements: Requirements | None = None
    #: ComfyUI folders this package can list and pass into a render. Keys are the
    #: kinds `list_library` accepts. Absent means the package lists nothing.
    library: dict[str, LibraryEntry] = Field(default_factory=dict)
    #: Starter prompts that suit this model, for a chat's empty screen. A chat front
    #: end reads them from model.yaml; easel itself does not use them.
    suggestions: list[Suggestion] = Field(default_factory=list)

    # Filled by `load_package`, not by the YAML.
    root: Path = Field(default=Path("."), exclude=True)
    guide: str = Field(default="", exclude=True)
    graphs: dict[str, dict] = Field(default_factory=dict, exclude=True)
    ui_workflows: dict[str, dict] = Field(default_factory=dict, exclude=True)

    def operation(self, name: str) -> Operation:
        op = self.operations.get(name)
        if op is None:
            raise PackageError(f"model '{self.name}' does not support operation '{name}' "
                               f"(it declares: {', '.join(sorted(self.operations))})")
        return op

    def graph(self, operation: str) -> dict:
        """A fresh, mutable copy of an operation's workflow graph."""
        self.operation(operation)
        return copy.deepcopy(self.graphs[operation])


def _read_json(path: Path, what: str) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise PackageError(f"{what} not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise PackageError(f"{what} is not valid JSON ({path}): {exc}") from None
    if not isinstance(data, dict):
        raise PackageError(f"{what} must be a JSON object: {path}")
    return data


def _validate_operation(pkg: ModelPackage, op_name: str, op: Operation, graph: dict) -> None:
    """Every declared slot and param must resolve against the workflow."""
    if "nodes" in graph and "links" in graph:
        raise PackageError(
            f"{pkg.name}/{op.workflow} is a UI-format workflow; export it with "
            "'Export (API)' in ComfyUI and reference the UI file as 'ui_workflow' instead")
    required = list(REQUIRED_SLOTS) + (["negative"] if pkg.negative else [])
    missing = [s for s in required if s not in op.slots]
    if missing:
        raise PackageError(f"{pkg.name}.{op_name}: missing required slot(s): {', '.join(missing)}")
    try:
        for name, spec in op.slots.items():
            slots.resolve(graph, name, spec)
        for name, param in op.params.items():
            slots.resolve(graph, f"params.{name}", param.slot)
    except slots.SlotError as exc:
        raise PackageError(f"{pkg.name}.{op_name}: {exc}") from None


def _validate_library(pkg: ModelPackage, graph: dict) -> None:
    """A catalog param either fills a real slot or names a stack spliced onto one wire."""
    op = pkg.operations["generate"]
    seen: set[str] = set()
    for kind, entry in pkg.library.items():
        if not kind:
            raise PackageError(f"{pkg.name}: a library kind needs a name")
        if entry.param in seen:
            raise PackageError(f"{pkg.name}: library entries share the param '{entry.param}'")
        seen.add(entry.param)
        if entry.insert is None:
            if entry.param not in op.params:
                raise PackageError(
                    f"{pkg.name} library '{kind}': param '{entry.param}' is not a generate param")
            continue
        if entry.param in op.params:
            raise PackageError(
                f"{pkg.name} library '{kind}': param '{entry.param}' is already a workflow slot")
        try:
            library_mod.require_wire(graph, entry.insert.into)
        except slots.SlotError as exc:
            raise PackageError(f"{pkg.name} library '{kind}': {exc}") from None


def load_package(root: Path) -> ModelPackage:
    """Load and validate the model package in `root` (a folder holding `model.yaml`)."""
    manifest = root / "model.yaml"
    try:
        raw = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise PackageError(f"no model.yaml in {root}") from None
    except yaml.YAMLError as exc:
        raise PackageError(f"{manifest} is not valid YAML: {exc}") from None
    try:
        pkg = ModelPackage.model_validate(raw)
    except ValueError as exc:
        raise PackageError(f"{manifest}: {exc}") from None
    pkg.root = root
    guide_path = root / GUIDE_FILE
    pkg.guide = guide_path.read_text(encoding="utf-8").strip() if guide_path.is_file() else ""
    if not pkg.guide:
        raise PackageError(f"{pkg.name}: {GUIDE_FILE} is missing or empty in {root}")
    if pkg.requirements and pkg.requirements.comfyforge_config:
        _read_json(root / pkg.requirements.comfyforge_config,
                   f"comfyforge config for {pkg.name}")
    for op_name, op in pkg.operations.items():
        graph = _read_json(root / op.workflow, f"workflow for {pkg.name}.{op_name}")
        _validate_operation(pkg, op_name, op, graph)
        if op_name == "generate":
            _validate_library(pkg, graph)
        pkg.graphs[op_name] = graph
        if op.ui_workflow:
            pkg.ui_workflows[op_name] = _read_json(
                root / op.ui_workflow, f"UI workflow for {pkg.name}.{op_name}")
    if pkg.library and "generate" not in pkg.graphs:
        raise PackageError(f"{pkg.name}: a library needs a 'generate' operation")
    return pkg


def list_packages(models_dir: Path) -> list[str]:
    """Names of the folders under `models_dir` that hold a model.yaml."""
    if not models_dir.is_dir():
        return []
    return sorted(p.name for p in models_dir.iterdir() if (p / "model.yaml").is_file())
