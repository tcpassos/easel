"""Operations on an earlier image: repaint a marked area, redraw it, enlarge it.

None of them has a workflow of its own. Each turns the package's filled `generate`
graph into what it needs, with ComfyUI core nodes only, at the places the package's
`anchors` name: the earlier image is encoded with the workflow's own VAE and takes the
place of the empty latent, and the sampler redoes `strength` of it.

`inpaint` also tells the sampler to change only the marked part and pastes the result
over the original, so nothing outside the mask moves, not even by the small amount a
trip through the VAE costs. The mask comes with a soft edge (see `canvas.soft_mask`);
`DifferentialDiffusion` makes the sampler follow that edge gradually, which is what
removes the seam.

`upscale` is `redraw` at a low strength on the image enlarged beforehand (see
`enlarged`): the sampler redoes the fine detail at the new size and keeps the picture.

`instruct` is the one that is not core nodes: the package names the file and the nodes
that change an image by a written instruction, and they are placed as a control's are.
"""
from __future__ import annotations

import io
from typing import Any

from PIL import Image

from easel.modelpkg import Anchors
from easel.render import control, library, slots

#: Sides of an enlarged image are multiples of this, as the image models expect.
SIDE_STEP = 16


def check_strength(strength: float) -> float:
    if isinstance(strength, bool) or not 0.0 < float(strength) <= 1.0:
        raise ValueError("strength must be above 0 and at most 1")
    return float(strength)


def enlarged_size(size: tuple[int, int], scale: float, max_side: int) -> tuple[int, int]:
    """The size `upscale` makes of an image of `size`: `scale` times larger, held to
    `max_side` on the longest side. Raises ValueError when that is no larger."""
    factor = min(scale, max_side / max(size))
    width, height = (max(SIDE_STEP, round(side * factor / SIDE_STEP) * SIDE_STEP) for side in size)
    if width * height <= size[0] * size[1]:
        raise ValueError(f"the image is {size[0]}x{size[1]} already; this model's upscale "
                         f"stops at {max_side} on the longest side")
    return width, height


def enlarged(image_path: str, size: tuple[int, int]) -> bytes:
    """The image resized to `size`, as a PNG for ComfyUI's `LoadImage`."""
    with Image.open(image_path) as img:
        buffer = io.BytesIO()
        img.convert("RGB").resize(size, Image.Resampling.LANCZOS).save(buffer, format="PNG")
        return buffer.getvalue()


def _fresh_ids(graph: dict):
    numeric = [int(key) for key in graph if str(key).isdigit()]
    candidate = max(numeric, default=0)
    while True:
        candidate += 1
        if str(candidate) not in graph:
            yield str(candidate)


def apply(graph: dict, anchors: Anchors, kind: str, image_name: str, strength: float) -> None:
    """Rewire the filled `generate` graph in place for the operation `kind` on the
    uploaded image `image_name`. For `inpaint` that file carries the mask in its alpha
    channel (transparent is repainted)."""
    strength = check_strength(strength)
    latent = library.require_wire(graph, anchors.latent)
    model = library.require_wire(graph, anchors.model)
    vae_node, vae_input = library.require_wire(graph, anchors.vae)
    image = library.require_wire(graph, anchors.image)
    ids = _fresh_ids(graph)
    load, encode = next(ids), next(ids)
    graph[load] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
    graph[encode] = {"class_type": "VAEEncode",
                     "inputs": {"pixels": [load, 0], "vae": graph[vae_node]["inputs"][vae_input]}}
    source = [encode, 0]
    if kind == "inpaint":
        masked, gradual, paste = next(ids), next(ids), next(ids)
        graph[masked] = {"class_type": "SetLatentNoiseMask",
                         "inputs": {"samples": source, "mask": [load, 1]}}
        source = [masked, 0]
        graph[gradual] = {"class_type": "DifferentialDiffusion",
                          "inputs": {"model": graph[model[0]]["inputs"][model[1]]}}
        graph[model[0]]["inputs"][model[1]] = [gradual, 0]
        graph[paste] = {"class_type": "ImageCompositeMasked",
                        "inputs": {"destination": [load, 0],
                                   "source": graph[image[0]]["inputs"][image[1]],
                                   "mask": [load, 1], "x": 0, "y": 0, "resize_source": False}}
        graph[image[0]]["inputs"][image[1]] = [paste, 0]
    graph[latent[0]]["inputs"][latent[1]] = source
    slots.apply(graph, slots.resolve(graph, "anchors.denoise", anchors.denoise), strength)


def instruct(graph: dict, operation: Any, spec: Any, image_name: str, instruction: str,
             size: tuple[int, int]) -> None:
    """Rewire the filled `generate` graph in place to change the uploaded image
    `image_name` as `instruction` says. `spec` is the package's `Instruct`. The image
    is made again from nothing at its own `size`, with the earlier one as reference,
    so the size slots are set here and the prompt slot takes the instruction."""
    for name, value in (("width", size[0]), ("height", size[1]), ("positive", instruction)):
        slots.apply(graph, slots.resolve(graph, name, operation.slots[name]), value)
    control.apply(graph, spec, image_name, 1.0, operation=operation)
