"""The mask canvas: a small page the chat shows inside the conversation, where the
user paints the area of an image to change.

Proof of concept. The page is an MCP App (`ui://easel/mask`): the chat program shows
it in a frame, and the page talks to easel through that program, by calling two tools
only the page can see. Neither the image nor the mask passes through the language model.

This module holds what does not depend on the server: reading the page, shrinking the
image for it, drawing the mask from the strokes it sends back, and joining mask and image into the one
file ComfyUI's `LoadImage` node reads.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

RESOURCE_URI = "ui://easel/mask"
RESOURCE_MIME = "text/html;profile=mcp-app"
#: Where `mark_area` puts the picture in its result, for the page only.
META_KEY = "easel/canvas"

#: Longest side of the image the page paints over. The mask comes back at this size.
CANVAS_MAX_SIDE = 1024
#: Longest stroke list the page may send. A scribble is a few hundred characters.
STROKES_MAX_CHARS = 20_000
#: How far the mask is grown and how much its edge is blurred, in pixels of a 896 px
#: wide image, before ComfyUI gets it. Tried on a pod: with these and differential
#: diffusion the seam around a repainted area is gone.
SOFT_GROW = 16
SOFT_BLUR = 16
#: A mask pixel at or above this is repainted.
THRESHOLD = 128

_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_STROKE = re.compile(r"^(\d{1,4})(e?):((?:-?\d{1,5},-?\d{1,5})(?: -?\d{1,5},-?\d{1,5})*)$")


class MaskError(ValueError):
    """The mask the page sent cannot be used."""


def page() -> str:
    return (Path(__file__).parent / "ui" / "mask.html").read_text(encoding="utf-8")


def safe_id(generation_id: str) -> str:
    """A generation id that is safe to use as a file name."""
    if not _ID.match(generation_id or ""):
        raise MaskError("not a generation id")
    return generation_id


def mask_path(data_dir: Path, generation_id: str) -> Path:
    return data_dir / "masks" / f"{safe_id(generation_id)}.png"


def canvas_jpeg(image_path: str) -> tuple[bytes, int, int]:
    """The image shrunk for the page, with the size it was shrunk to."""
    with Image.open(image_path) as img:
        img = img.convert("RGB")
        img.thumbnail((CANVAS_MAX_SIDE, CANVAS_MAX_SIDE))
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=85)
        return buffer.getvalue(), img.width, img.height


def canvas_size(image_size: tuple[int, int]) -> tuple[int, int]:
    """The size the page paints at for an image of `image_size`."""
    probe = Image.new("1", image_size)
    probe.thumbnail((CANVAS_MAX_SIDE, CANVAS_MAX_SIDE))
    return probe.size


def draw_mask(strokes: str, image_size: tuple[int, int]) -> Image.Image:
    """The page's brush strokes as a black and white image of `image_size`: white is
    repainted.

    The page sends what the user drew rather than a picture of it, so the message stays
    short enough for a chat program to show when it asks the user to confirm it. One
    stroke is `size:x,y x,y ...` in canvas pixels, `size` being the brush width; an `e`
    after the size makes it an eraser stroke. Strokes are joined by `;`, in the order
    they were drawn."""
    text = (strokes or "").strip()
    if not text:
        raise MaskError("nothing is painted")
    if len(text) > STROKES_MAX_CHARS:
        raise MaskError("too many strokes")
    canvas = canvas_size(image_size)
    scale = image_size[0] / canvas[0]
    mask = Image.new("L", image_size, 0)
    draw = ImageDraw.Draw(mask)
    for stroke in text.split(";"):
        match = _STROKE.match(stroke.strip())
        if not match:
            raise MaskError("a stroke is not in the form size:x,y x,y")
        size = int(match.group(1))
        if not 1 <= size <= CANVAS_MAX_SIDE:
            raise MaskError("brush size out of range")
        fill = 0 if match.group(2) else 255
        points = []
        for pair in match.group(3).split():
            x, y = (int(v) for v in pair.split(","))
            if not (-size <= x <= canvas[0] + size and -size <= y <= canvas[1] + size):
                raise MaskError("a stroke leaves the canvas")
            points.append((x * scale, y * scale))
        width = max(1, round(size * scale))
        radius = width / 2
        if len(points) > 1:
            draw.line(points, fill=fill, width=width, joint="curve")
        for x, y in (points[0], points[-1]):          # round ends, and single taps
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)
    if mask.getbbox() is None:
        raise MaskError("nothing is painted")
    return mask


def save_mask(data_dir: Path, generation_id: str, image_path: str, strokes: str) -> dict:
    """Draw the page's strokes at the image's size and store the mask. Returns what
    was stored."""
    with Image.open(image_path) as img:
        size = img.size
    mask = draw_mask(strokes, size)
    path = mask_path(data_dir, generation_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    mask.save(path, format="PNG")
    painted = sum(mask.histogram()[THRESHOLD:])
    return {"mask_path": str(path), "width": size[0], "height": size[1],
            "painted_percent": round(100 * painted / (size[0] * size[1]), 1)}


def draw_sketch(strokes: str, size: tuple[int, int]) -> Image.Image:
    """The page's pen strokes as a drawing of `size`: dark lines on white."""
    return Image.eval(draw_mask(strokes, size), lambda v: 255 - v).convert("RGB")


#: `soft_mask` works on a copy this small on its short side: growing a mask costs
#: time with the area, and a blurred edge loses nothing by being made small.
SOFT_WORK_SIDE = 448


def soft_mask(mask: Image.Image) -> Image.Image:
    """The mask grown a little and blurred at the edge, so the repainted area fades
    into the picture instead of ending on a line. The amounts were measured on a
    ~900 px image and go with the image's size."""
    work = mask
    if min(mask.size) > SOFT_WORK_SIDE:
        factor = SOFT_WORK_SIDE / min(mask.size)
        work = mask.resize((round(mask.width * factor), round(mask.height * factor)),
                           Image.Resampling.BILINEAR)
    scale = min(work.size) / 896
    grow, blur = round(SOFT_GROW * scale), SOFT_BLUR * scale
    grown = work.filter(ImageFilter.MaxFilter(grow * 2 + 1)) if grow else work
    soft = grown.filter(ImageFilter.GaussianBlur(blur))
    return soft if soft.size == mask.size else soft.resize(mask.size, Image.Resampling.BICUBIC)


def masked_image(image_path: str, mask_file: Path, *, soft: bool = True) -> bytes:
    """Image and mask as one PNG for ComfyUI's `LoadImage`: that node reads the mask
    from the alpha channel, where a transparent pixel is one to repaint."""
    with Image.open(image_path) as img, Image.open(mask_file) as mask:
        rgba = img.convert("RGBA")
        grey = mask.convert("L").resize(rgba.size)
        alpha = (soft_mask(grey) if soft else grey).point(lambda v: 255 - v)
        rgba.putalpha(alpha)
        buffer = io.BytesIO()
        rgba.save(buffer, format="PNG")
        return buffer.getvalue()
