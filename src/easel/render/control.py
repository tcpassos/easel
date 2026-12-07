"""Make a new image follow the shapes of an earlier one.

A package declares each control it has under `controls`: the file that does it and a
small piece of workflow (`nodes`) that easel puts on the model wire for the one render
that asks for it. With no control asked for, the graph is unchanged.

In `nodes`, an input may be a link to another node of the piece (`[key, output]`) or
one of four values easel fills in: `$model` (the wire being replaced), `$image` (the
earlier image, already at the size of the render), `$file` and `$strength`. The last
node's first output takes the place of `$model`. How the earlier image becomes what
the control file expects (an edge detector, say) is part of the piece, so nothing
here names a node type.
"""
from __future__ import annotations

import io
from typing import Any

from PIL import Image, ImageOps

from easel.render import library, slots

PLACEHOLDERS = ("$model", "$image", "$file", "$strength")
#: The ones a piece has to use: it replaces the model wire, and it follows the image.
REQUIRED = ("$model", "$image")


def check_nodes(nodes: dict[str, Any]) -> None:
    """Raise ValueError unless `nodes` is a piece of workflow `apply` can place."""
    if not nodes:
        raise ValueError("'nodes' is empty")
    used: set[str] = set()
    for key, node in nodes.items():
        if not isinstance(node, dict) or not isinstance(node.get("class_type"), str):
            raise ValueError(f"node '{key}' needs a 'class_type'")
        extra = sorted(set(node) - {"class_type", "inputs"})
        if extra:
            raise ValueError(f"node '{key}': unknown field(s): {', '.join(extra)}")
        inputs = node.get("inputs") or {}
        if not isinstance(inputs, dict):
            raise ValueError(f"node '{key}': 'inputs' must be a mapping")
        for name, value in inputs.items():
            if isinstance(value, str) and value.startswith("$"):
                if value not in PLACEHOLDERS:
                    raise ValueError(f"node '{key}.{name}': unknown value '{value}' "
                                     f"(known: {', '.join(PLACEHOLDERS)})")
                used.add(value)
            elif isinstance(value, list):
                if (len(value) != 2 or value[0] not in nodes
                        or isinstance(value[1], bool) or not isinstance(value[1], int)):
                    raise ValueError(f"node '{key}.{name}': a link is [node of this piece, "
                                     "output number]")
    missing = [name for name in REQUIRED if name not in used]
    if missing:
        raise ValueError(f"'nodes' never uses {' or '.join(missing)}")


def parse(value: Any, kinds: dict[str, Any]) -> dict[str, Any] | None:
    """What a caller passed as `control`, checked: {kind, generation_id, strength}.
    `None` means no control. `kinds` is what the package declares."""
    if value is None:
        return None
    if not kinds:
        raise ValueError("this model has no controls")
    if not isinstance(value, dict):
        raise ValueError("control must be an object with 'generation_id'")
    extra = sorted(set(value) - {"kind", "generation_id", "strength"})
    if extra:
        raise ValueError(f"control: unknown field(s): {', '.join(extra)}")
    kind = value.get("kind") or next(iter(kinds))
    if kind not in kinds:
        raise ValueError(f"control: unknown kind '{kind}'. This model has: {', '.join(kinds)}")
    source = value.get("generation_id")
    if not isinstance(source, str) or not source:
        raise ValueError("control: 'generation_id' names the image to follow")
    strength = value.get("strength", kinds[kind].strength)
    if isinstance(strength, bool) or not isinstance(strength, (int, float)) or not 0 < strength <= 2:
        raise ValueError("control: 'strength' must be above 0 and at most 2")
    return {"kind": kind, "generation_id": source, "strength": float(strength)}


def fitted(image_path: str, size: tuple[int, int]) -> bytes:
    """The image at exactly `size`, cropped around its centre where the proportions
    differ, as a PNG for ComfyUI's `LoadImage`."""
    with Image.open(image_path) as img:
        buffer = io.BytesIO()
        ImageOps.fit(img.convert("RGB"), size, Image.Resampling.LANCZOS).save(buffer, format="PNG")
        return buffer.getvalue()


def apply(graph: dict, control: Any, image_name: str, strength: float) -> None:
    """Put the control's nodes on the model wire of the filled graph, in place,
    following the uploaded image `image_name`."""
    node_id, input_name = library.require_wire(graph, control.into)
    numeric = [int(key) for key in graph if str(key).isdigit()]
    first = max(numeric, default=0) + 1
    load = str(first)
    graph[load] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
    ids = {key: str(first + 1 + index) for index, key in enumerate(control.nodes)}
    filled = {"$model": graph[node_id]["inputs"][input_name], "$image": [load, 0],
              "$file": control.file, "$strength": strength}
    for key, node in control.nodes.items():
        inputs = {}
        for name, value in (node.get("inputs") or {}).items():
            if isinstance(value, str) and value in filled:
                value = filled[value]
            elif slots.is_link(value) and value[0] in ids:
                value = [ids[value[0]], value[1]]
            inputs[name] = value
        graph[ids[key]] = {"class_type": node["class_type"],
                           "_meta": {"title": node["class_type"]}, "inputs": inputs}
    graph[node_id]["inputs"][input_name] = [ids[next(reversed(control.nodes))], 0]
