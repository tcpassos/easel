"""Repaint the marked area of an earlier image. Proof of concept.

There is no inpaint workflow in the model packages yet: this turns a package's
`generate` graph into one, with ComfyUI core nodes only. The image (with the mask in
its alpha channel) replaces the empty latent, the sampler is told to change only the
masked part, and the result is pasted over the original so that nothing outside the
mask moves, not even by the small amount a trip through the VAE costs. The mask comes
with a soft edge (see `canvas.soft_mask`); `DifferentialDiffusion` makes the sampler
follow that edge gradually, which is what removes the seam.
"""
from __future__ import annotations

from easel.modelpkg import PackageError
from easel.render import slots

OPERATION = "inpaint"


def _only(graph: dict, class_type: str) -> str:
    found = slots.find_nodes(graph, class_type)
    if len(found) != 1:
        raise PackageError(f"inpaint needs exactly one {class_type} node in the workflow, "
                           f"found {len(found)}")
    return found[0]


def edit_graph(graph: dict, image_name: str, denoise: float) -> None:
    """Rewire `graph` in place to repaint the transparent part of `image_name`."""
    if not 0.0 < denoise <= 1.0:
        raise ValueError("denoise must be above 0 and at most 1")
    sampler, decode, save = (_only(graph, name) for name in ("KSampler", "VAEDecode", "SaveImage"))
    vae = graph[decode]["inputs"]["vae"]
    ids = iter(str(n) for n in range(max(int(k) for k in graph if k.isdigit()) + 1, 10**9))
    load, encode, masked, paste, gradual = (next(ids) for _ in range(5))
    graph[load] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
    graph[encode] = {"class_type": "VAEEncode", "inputs": {"pixels": [load, 0], "vae": vae}}
    graph[masked] = {"class_type": "SetLatentNoiseMask",
                     "inputs": {"samples": [encode, 0], "mask": [load, 1]}}
    graph[gradual] = {"class_type": "DifferentialDiffusion",
                      "inputs": {"model": graph[sampler]["inputs"]["model"]}}
    graph[sampler]["inputs"]["model"] = [gradual, 0]
    graph[sampler]["inputs"]["latent_image"] = [masked, 0]
    graph[sampler]["inputs"]["denoise"] = float(denoise)
    graph[paste] = {"class_type": "ImageCompositeMasked",
                    "inputs": {"destination": [load, 0], "source": [decode, 0],
                               "mask": [load, 1], "x": 0, "y": 0, "resize_source": False}}
    graph[save]["inputs"]["images"] = [paste, 0]
