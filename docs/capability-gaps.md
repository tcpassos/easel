# Image capabilities easel does not have yet

A survey made on 11 December 2026 of what a chat cannot ask easel for today, how
other projects offer each thing, and what could carry it here. It is a starting point
for deciding what to build, not a plan anyone has committed to.

**Nothing below was rendered.** It comes from reading easel, ComfyUI (v0.47.1, the
version the image pins, and master), model pages and repositories. Every candidate has
to be measured on a real ComfyUI before it goes into a package, as
[Adding an image model](adding-a-model.md) describes. Where a claim was not checked at
its source it says so.

## Summary

| # | Capability | Where it would enter | New files or nodes | Effort |
|---|---|---|---|---|
| 1 | [Several variations in one call](#1-several-variations-in-one-call) | `render(count=…)` | none | S–M |
| 2 | [Expand the image](#2-expand-the-image) | `edit(id, "expand")`, built by easel | none at first | S |
| 3 | [Character reference](#3-character-and-style-reference) | a control kind, `character` | one file per model | S + measuring |
| 4 | [Style reference](#3-character-and-style-reference) | a control kind, `style` | one file per model; a node for Anima | S + measuring |
| 5 | [An image of the user's as the source](#4-an-image-of-the-users-as-the-source) | a new tool and page | none | M |
| 6 | [Transparent background](#5-transparent-background) | `edit(id, "cutout")`, built by easel | one file, core nodes | S–M |
| 7 | [Redo faces automatically](#6-redo-faces-automatically) | `edit(id, "detail")`, built by easel | a detector file, core nodes | M |
| 8 | [More than one control](#7-more-than-one-control) | `control` takes a list | none | S–M |
| 9 | [A prompt for each region](#8-a-prompt-for-each-region) | `render(regions=…)` | none at first | M |

The order is the suggested one: cheap and free of model risk first, then what users
ask for most, then what needs a design decision or the most measuring.

## 1. Several variations in one call

**The gap.** One `render` is one image. To offer a choice the chat calls it again and
again.

**Elsewhere.** A1111 separates batch count (runs in sequence) from batch size (in
parallel). Fooocus has "Image Number" and runs the seeds one after another, each one
more than the last.

**For easel.** `render(count=1..4)` queued as that many separate generations with
seeds s, s+1, …, each with its own record, so `edit` and reusing a seed work as they
do now. One numbered contact sheet as the preview instead of four previews (about a
quarter of the context).

Not ComfyUI's `batch_size`: it draws the noise of every image from one seed, so the
second image cannot be made again from a seed, and easel's record, preview and `edit`
only know `images[0]`.

**To settle.** The total time against the render wait; a status for a group that is
still running; whether the contact sheet shows in Open WebUI.

## 2. Expand the image

**The gap.** No way to make the canvas larger and fill the new area.

**Elsewhere.** Fooocus: tick left, right, top, bottom; each side grows by a fixed 30%.
InvokeAI and Krita AI Diffusion: drag the frame or extend the canvas, with a choice of
how the new area is pre-filled. ComfyUI core has `ImagePadForOutpaint`.

**Status.** Written and unit-tested, not yet run on a model: see "To measure".

**For easel.** A new operation built by easel, `edit(id, "expand", sides=[…])`, with a
fixed amount like Fooocus: 30% of the picture for each side, on the 16 px grid. It is
the `inpaint` graph on a larger canvas filled with the picture's edge, with all the
new area as the mask and the paint fading 64 px into the old picture. There is no
strength: below 1 the fill would show. The package opts in with
`expand: {max_pixels}`.

Later a package could bring its own piece under the same promise:

- Anima: `anima-lllite-inpainting-v2` from
  [Comfy-Org/Anima-LLLite](https://huggingface.co/Comfy-Org/Anima-LLLite), through the
  core `AnimaLLLiteApply` node (it takes a mask). Krita AI Diffusion uses it.
- Krea 2: [Cierpliwy/krea2-inpaint-edit](https://huggingface.co/Cierpliwy/krea2-inpaint-edit),
  through the Ostris nodes the package already has. Trained on Raw; Turbo not stated.

**To measure.** A seam or a second subject at 30% and 50%, one side and two; total
pixels above what the model was trained at.

## 3. Character and style reference

**The gap.** Controls carry structure only (lines, depth, pose). There is no "the same
character in another scene" and no "in the style of this image".

**Elsewhere.** Midjourney has `--oref` (a character or object) and `--sref` (a style),
each with a weight. NovelAI has Character Reference and Vibe Transfer. Fooocus,
InvokeAI, Krita AI Diffusion and IPAdapter share the pattern: one image, a type, a
strength. The simplest form users meet is exactly that.

**For easel.** Two new control kinds, with no change to the server beyond their line
in `_CONTROL_HELP`:

| Kind | What it would promise |
|---|---|
| `character` | The person or character of the earlier image comes back (face, hair, outfit unless the prompt changes it); the prompt decides the pose, the place and the framing |
| `style` | How the earlier image is drawn or shot (lines, palette, light, medium) carries over; the prompt decides who and what |

Candidates, each one a file and a piece of workflow that fits the control contract:

| Model | Kind | Candidate | Node | Notes |
|---|---|---|---|---|
| Anima | `character` | [AnticPan/Anima-Role-Ref-KV](https://huggingface.co/AnticPan/Anima-Role-Ref-KV) v2.0, 264 MB | `AnimaRoleRefKVApply`, already installed | It is a character-reference adapter first; easel uses only its pose input today. The author recommends v2.0 for character alone |
| Anima | `character`, `style` | [SnapRef v2s](https://huggingface.co/0ppxnhximxr/snapref-v2s), 543 MB | its own `SnapRef` node (new) | One file with modes `cs`, `char` and `style`. The style mode is a preview |
| Anima | `character` | SnapRef v2a, 382 MB | `AnimaRefAdapter`, already installed | No style mode through this node |
| Krea 2 | `style` | [ostris/krea2_turbo_style_reference](https://huggingface.co/ostris/krea2_turbo_style_reference), 457 MB | Ostris nodes, already installed | Trained on Turbo; 1–2 images. Whether `kv_cache` should be on is not stated |
| Krea 2 | `character` | [conradlocke/krea2-identity-edit](https://huggingface.co/conradlocke/krea2-identity-edit) V2, 457 MB | krea2edit nodes, already installed | Made for people in photos. Non-commercial without the author's licence |

**Limits of using controls for this.** One control a render (so no character with a
pose until [7](#7-more-than-one-control)); the reference is cropped to the shape of the
render; neither kind may be first in the file, since the first is the default.

**Risks.** The Anima adapters were tested by their authors on the base model with
CFG around 4. easel runs Anima-Turbo at CFG 1, where a reference that lives only in
the positive pass may weigh less. The Anima files and Identity Edit are non-commercial.

**To measure first.** Anima: Role-Ref-KV v2.0 as `character`, then SnapRef v2s
`style`. Krea 2: the Ostris style file with `kv_cache` off and on, then Identity Edit
V2 on a photo and on an illustration.

## 4. An image of the user's as the source

**The gap.** `edit` and `control` take only a `generation_id`: an image easel made, or
a drawing from `sketch`. A photo attached in the chat cannot be edited or followed.
Everything else on this page gets more useful once this exists.

**Status.** Written as one tool, `import_image`: with `url` it brings in an image that
is online (design D below, with the guards); without it, a page lets the user give a
file (design A; the page is mcp-canvas's `picture` mode). Both end in the same core.
What A needed beyond this table: the page's frame may connect only to hosts easel
declares, so easel declares its public address on the page's resource; the picture
goes to `POST /images/<id>.png?key=`, the one prefix that reaches easel from the
browser in the chat image, with a key made for that picture and kept in memory; and
where the page cannot connect (the frame forbids it, or easel runs over stdio) it
hands the picture to a tool of its own instead, without being told to. Checked with
the real page in a frame with no origin against easel over HTTP, both ways. Not yet
seen inside Open WebUI or Claude Desktop, and never fetched from a real host.

**In the code.** `save_sketch` already does what an import needs: a PNG in the images
folder and a finished generation record. An import is the same with another
`operation`, a package chosen at import time, a size brought to a multiple of 16 under
a pixel cap, and `prompt` required later (an edit falls back to the source's prompt,
and an import has none).

**How an attachment can reach the server.**

- Open WebUI (v0.14.0, read in source): a tool gets only the arguments the model
  writes. The attachment goes to the model as an image, not to the server. A page's own
  tool call is confirmed by the user in a dialog that prints the arguments, so an image
  as base64 would fill it.
- Claude Desktop: chat uploads are not handed to MCP servers (community reports, not
  verified here). A page's call to its own server is not confirmed.
- Other MCP servers for ComfyUI take a URL, base64 or a local path. Base64 costs the
  model its context; a path only works on the same machine. fal hands out a signed
  upload URL.

**Designs.**

| | How | Both clients | Notes |
|---|---|---|---|
| A | A page (an mcp-canvas "import" mode: pick, paste or drop) that posts the file straight to easel on a signed one-use URL, like `/images/` | Yes, if easel is reachable from the browser | The recommended one. Needs an upload route, a size cap, a check of the bytes |
| B | The page sends base64 through its tool call | Poor in Open WebUI (the dialog) | Only after shrinking the image hard |
| C | `import_image(file_id)`, fetched from Open WebUI's files API | Open WebUI only | Small; needs an API key and a setting changed |
| D | `import_image(url)` | Yes, for images already online | Fetching a URL the model gives is a risk to guard (private addresses, redirects, size) |

**To verify before building A.** That Claude Desktop lets a page post to a declared
host of a local server; that pick, paste and drop work inside both clients' frames.

## 5. Transparent background

**The gap.** No cut-out and no PNG with alpha.

**Elsewhere.** rembg, BiRefNet, BRIA RMBG (non-commercial weights), and ComfyUI custom
nodes that wrap them, several with heavy or conflicting dependencies. LayerDiffuse
generates with transparency, for SD 1.5 and SDXL only: not for these two models.

**For easel.** ComfyUI core already has it (`comfy_extras/nodes_bg_removal.py`):
`LoadBackgroundRemovalModel` and `RemoveBackground`, then `InvertMask` and
`JoinImageWithAlpha`. A new operation built by easel, `edit(id, "cutout")`, with no
sampler; the package declares the file.

| File | Size | Licence | For |
|---|---|---|---|
| [Comfy-Org/BiRefNet](https://huggingface.co/Comfy-Org/BiRefNet) `lucida.safetensors` | 885 MB | MIT | Trained on an anime set; first choice for Anima |
| same, `birefnet.safetensors` | 444 MB | MIT | General; the fallback for photos |

"Generate it transparent" is then a render on a plain background followed by `cutout`.

**What easel has to change.** A graph that is not built on the `generate` workflow; a
preview that shows the cut (today it converts to RGB, which would show the image
uncut); later edits of a cut-out either keep the alpha or are refused.

**To measure.** Hair and soft edges; the two files on photos; whether Open WebUI
shows the transparency.

## 6. Redo faces automatically

**The gap.** A small face in a wide shot comes out poor, and fixing it means
`mark_area`, painting and `inpaint`.

**Elsewhere.** A1111's ADetailer and ComfyUI's Impact Pack `FaceDetailer`: detect,
crop with padding, sample at a low strength, paste back. They depend on ultralytics
(AGPL) or are GPL, and bring large dependencies.

**For easel.** Detection with core nodes, cropping and pasting in easel with Pillow:

1. A small detection graph that ends in an image of the mask.
2. easel finds the regions; with none, it says so.
3. For each one, the existing `inpaint` path on a padded crop enlarged to about 1 MP,
   at a strength near 0.4.
4. easel scales the result back and pastes it with a soft edge.

Detectors in core: `SAM3_Detect` with the word "face"
([Comfy-Org/sam3.1](https://huggingface.co/Comfy-Org/sam3.1), 1.75 GB, Meta's SAM
licence), or `SDPoseFaceBBoxes` from the pose model the Krea 2 package already
installs (the Anima package does not install SDPose). MediaPipe's face detector is in
core too (5 MB) and is likely weak on anime.

A new operation, `edit(id, "detail")`, promising that faces are redone at a higher
resolution and nothing outside them changes. Hands only after they are measured.

**To measure.** Strength 0.3 to 0.6, padding, the smallest face worth redoing; SAM 3
against SDPose on anime and on photos; a seam or a shift of colour at the paste.

## 7. More than one control

**The gap.** `control` takes one: no pose with depth.

**Elsewhere.** A1111's ControlNet units, InvokeAI's control layers.

**For easel.** `control` also accepts a list. The code that places a control can
already be run twice; what is missing is the argument, the record, and one generic
rule: refuse two controls whose `also` name the same wire. That rule covers the known
collision without naming a model: on Krea 2, `pose` and `lines` both replace the
prompt.

**To measure.** Anima lines with depth, and depth with pose; Krea 2 depth with pose.
Strengths probably have to come down when combined.

## 8. A prompt for each region

**The gap.** "The girl on the left, the cat on the right", each with its own text.

**Elsewhere.** Forge Couple's basic mode: one line of the prompt for each tile, in
rows or columns; its author says that covers most uses. Regional Prompter's table
lists Anima and Krea 2 as supported. Krita AI Diffusion has region layers, each with a
prompt.

**For easel.** `render(regions=[{"area": "left", "prompt": …}])` with named areas, so
it works by text in any chat. Built with core `ConditioningSetMask` and
`ConditioningCombine`: the sampler handles masked prompts for any model, and still
does at CFG 1. Each region is one more pass of the model.

A painted layout could follow: mcp-canvas has regions today only over a picture, not
on a blank sheet.

Single-pass alternatives exist as custom nodes if the core way separates badly:
[Comfyui-Anima-Regional-Conditioning](https://github.com/Sen-sou/Comfyui-Anima-Regional-Conditioning)
and [ComfyUI-Krea2-Regional](https://github.com/januspluto/ComfyUI-Krea2-Regional) (beta).

**Risks.** Regions may not separate cleanly in the 8 to 10 steps of the Turbo files.
On Krea 2, regions with `pose` or `lines` collide on the prompt wire and would be
refused at first.

**To measure.** Two subjects, left and right, on both models, a few seeds.

## Not image, and not surveyed here

Video, and reaching the chat's LLM from inside ComfyUI.
