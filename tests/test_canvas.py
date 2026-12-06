"""The mask canvas: drawing the mask from the page's strokes, and what ComfyUI is given."""
from __future__ import annotations

import io

import pytest
from PIL import Image

from easel import canvas


def _picture(tmp_path, size=(896, 1152)):
    path = tmp_path / "picture.png"
    Image.new("RGB", size, (40, 90, 160)).save(path)
    return str(path)


def test_the_page_paints_on_a_shrunk_image():
    assert canvas.canvas_size((896, 1152)) == (796, 1024)
    assert canvas.canvas_size((512, 512)) == (512, 512)


def test_strokes_are_drawn_at_the_image_size(tmp_path):
    # Canvas is 796 wide for an 896 wide image: canvas (398, 512) is the image's middle.
    stored = canvas.save_mask(tmp_path, "gen1", _picture(tmp_path), "80:300,512 500,512")
    with Image.open(stored["mask_path"]) as mask:
        assert mask.size == (896, 1152)
        assert mask.getpixel((448, 576)) == 255
        assert mask.getpixel((448, 576 + 40)) == 255     # within half the brush width
        assert mask.getpixel((448, 576 + 60)) == 0
        assert mask.getpixel((10, 10)) == 0
    assert 0 < stored["painted_percent"] < 20


def test_a_tap_paints_a_dot_and_an_eraser_stroke_removes(tmp_path):
    picture = _picture(tmp_path)
    canvas.save_mask(tmp_path, "gen1", picture, "100:400,500")
    with Image.open(canvas.mask_path(tmp_path, "gen1")) as mask:
        assert mask.getpixel((450, 563)) == 255
    canvas.save_mask(tmp_path, "gen1", picture, "100:200,500 600,500;40e:400,500")
    with Image.open(canvas.mask_path(tmp_path, "gen1")) as mask:
        assert mask.getpixel((450, 563)) == 0            # erased middle
        assert mask.getpixel((250, 563)) == 255


@pytest.mark.parametrize("bad", ["", "   ", "abc", "50:1,2;", "50:1,2 3", "0:5,5",
                                 "50:99999,5", "5000:5,5", "50e:400,500"])
def test_strokes_that_cannot_be_drawn_are_refused(tmp_path, bad):
    with pytest.raises(canvas.MaskError):
        canvas.save_mask(tmp_path, "gen1", _picture(tmp_path), bad)


def test_a_very_long_stroke_list_is_refused(tmp_path):
    with pytest.raises(canvas.MaskError, match="too many"):
        canvas.save_mask(tmp_path, "gen1", _picture(tmp_path), "9:" + " ".join(["5,5"] * 6000))


@pytest.mark.parametrize("bad", ["../x", "a/b", "", "x" * 65])
def test_generation_id_cannot_leave_the_masks_folder(tmp_path, bad):
    with pytest.raises(canvas.MaskError):
        canvas.mask_path(tmp_path, bad)


def test_comfyui_gets_the_painted_area_as_transparent(tmp_path):
    picture = _picture(tmp_path)
    canvas.save_mask(tmp_path, "gen1", picture, "80:300,512 500,512")
    data = canvas.masked_image(picture, canvas.mask_path(tmp_path, "gen1"))
    with Image.open(io.BytesIO(data)) as rgba:
        assert rgba.mode == "RGBA" and rgba.size == (896, 1152)
        assert rgba.getpixel((448, 576))[3] == 0         # LoadImage repaints alpha 0
        assert rgba.getpixel((10, 10)) == (40, 90, 160, 255)
        # The edge fades: just outside the painted stroke is partly repainted.
        assert 0 < rgba.getpixel((448, 576 + 60))[3] < 255
    hard = canvas.masked_image(picture, canvas.mask_path(tmp_path, "gen1"), soft=False)
    with Image.open(io.BytesIO(hard)) as rgba:
        assert rgba.getpixel((448, 576 + 60))[3] == 255


def test_the_page_makes_no_outside_request():
    page = canvas.page()
    assert "http://" not in page and "https://" not in page
    assert "ui/initialize" in page and "save_mask" in page


def test_inpaint_rewires_the_generate_workflow():
    import json
    from pathlib import Path

    from easel.render import inpaint

    for model in ("anima", "krea2"):
        graph = json.loads((Path(__file__).parents[1] / "models" / model / "generate.json").read_text())
        inpaint.edit_graph(graph, "easel-x.png", 0.8)
        by_type = {node["class_type"]: node for node in graph.values()}
        sampler = by_type["KSampler"]["inputs"]
        assert sampler["denoise"] == 0.8
        assert graph[sampler["latent_image"][0]]["class_type"] == "SetLatentNoiseMask"
        assert graph[sampler["model"][0]]["class_type"] == "DifferentialDiffusion"
        assert by_type["LoadImage"]["inputs"]["image"] == "easel-x.png"
        assert by_type["VAEEncode"]["inputs"]["vae"] == by_type["VAEDecode"]["inputs"]["vae"]
        assert graph[by_type["SaveImage"]["inputs"]["images"][0]]["class_type"] == "ImageCompositeMasked"


def test_inpaint_refuses_a_denoise_out_of_range():
    from easel.render import inpaint

    with pytest.raises(ValueError):
        inpaint.edit_graph({}, "x.png", 0)
