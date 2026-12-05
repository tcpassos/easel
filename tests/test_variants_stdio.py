"""Krea 2's variants through the real server over stdio, against a fake ComfyUI that
lists model files as ComfyUI does (`GET /models/<folder>`)."""
from __future__ import annotations

import io
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import ClassVar
from urllib.parse import urlparse

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image

FP8, NVFP4 = "krea2_turbo_fp8_scaled.safetensors", "krea2_turbo_nvfp4.safetensors"
KREA2 = Path(__file__).resolve().parents[1] / "models" / "krea2"


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), (30, 120, 200)).save(buffer, "PNG")
    return buffer.getvalue()


class _Comfy(BaseHTTPRequestHandler):
    png = _png()
    files: ClassVar[list[str]] = []
    submitted: ClassVar[list[dict]] = []

    def log_message(self, *args):
        pass

    def _json(self, payload, code=200):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).submitted.append(body["prompt"])
        self._json({"prompt_id": "p1", "node_errors": {}})

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/history/p1":
            self._json({"p1": {"status": {"status_str": "success", "completed": True},
                               "outputs": {"9": {"images": [
                                   {"filename": "out.png", "subfolder": "", "type": "output"}]}}}})
        elif path == "/view":
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(self.png)))
            self.end_headers()
            self.wfile.write(self.png)
        elif path == "/object_info":
            graph = json.loads((KREA2 / "generate.json").read_text(encoding="utf-8"))
            self._json({node["class_type"]: {} for node in graph.values()}
                       | {"LoraLoaderModelOnly": {}})
        elif path == "/models/diffusion_models":
            self._json(type(self).files)
        elif path.startswith("/models/"):
            self._json([])
        else:
            self._json({}, 404)


@pytest.fixture
def comfy():
    _Comfy.submitted, _Comfy.files = [], []
    server = HTTPServer(("127.0.0.1", 0), _Comfy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def _session(comfy: str, tmp_path: Path, model: str):
    env = dict(os.environ, EASEL_COMFYUI_URL=comfy, EASEL_DATA_DIR=str(tmp_path / "data"),
               EASEL_MODEL=model)
    return stdio_client(StdioServerParameters(command=sys.executable, args=["-m", "easel.server"],
                                              env=env, cwd=str(tmp_path)))


async def _call(session, tool: str, **args) -> str:
    return (await session.call_tool(tool, args)).content[0].text


async def _render(session, **params) -> str:
    """Render once and return the model file the submitted graph loads."""
    args = {"prompt": "a lighthouse on a cliff", "seed": 1}
    if params:
        args["params"] = params
    summary = json.loads(await _call(session, "render", **args))
    assert summary["status"] == "done", summary
    assert summary["params"]["model"] == _Comfy.submitted[-1]["1"]["inputs"]["unet_name"]
    return summary["params"]["model"]


@pytest.mark.asyncio
async def test_krea2_picks_the_installed_file_and_follows_a_choice(comfy, tmp_path):
    async with _session(comfy, tmp_path, "krea2") as (read, write), \
            ClientSession(read, write) as session:
        await session.initialize()

        # Nothing installed: the first variant, and the report says where its file is.
        report = json.loads(await _call(session, "check_environment"))
        assert report["ready"] is True
        assert (report["variant"], report["variant_source"]) == ("turbo_fp8_scaled", "default")
        assert report["weights"][0]["installed"] is False
        assert report["weights"][0]["url"].endswith("/diffusion_models/" + FP8)

        # Only the nvfp4 file: it is used without any setting.
        _Comfy.files = [NVFP4]
        report = json.loads(await _call(session, "check_environment"))
        assert (report["variant"], report["variant_source"]) == ("turbo_nvfp4", "installed")
        assert report["requirements"]["min_vram_gb"] == 12
        assert report["requirements"]["comfyforge_config"].endswith("comfyforge.turbo_nvfp4.json")
        assert report["weights"][0] == {"kind": "model", "param": "model", "file": NVFP4,
                                        "installed": True}
        assert f"`model` `{NVFP4}` (in use)" in await _call(session, "get_guide")
        assert await _render(session) == NVFP4

        # Both files: the first declared one, until a file is named or chosen.
        _Comfy.files = [NVFP4, FP8]
        assert await _render(session) == FP8
        assert await _render(session, model=NVFP4) == NVFP4
        assert await _render(session) == FP8
        chosen = json.loads(await _call(session, "use_file", kind="model", name=NVFP4))
        assert chosen["in_use"] == NVFP4
        report = json.loads(await _call(session, "check_environment"))
        assert (report["variant"], report["variant_source"]) == ("turbo_nvfp4", "file")
        assert await _render(session) == NVFP4
        assert json.loads(await _call(session, "use_file", kind="model"))["in_use"] == FP8
        assert await _render(session) == FP8


@pytest.mark.asyncio
async def test_krea2_variant_named_in_easel_model(comfy, tmp_path):
    _Comfy.files = [NVFP4, FP8]
    async with _session(comfy, tmp_path, "krea2:turbo_nvfp4") as (read, write), \
            ClientSession(read, write) as session:
        await session.initialize()
        report = json.loads(await _call(session, "check_environment"))
        assert (report["variant"], report["variant_source"]) == ("turbo_nvfp4", "EASEL_MODEL")
        assert await _render(session) == NVFP4
        assert await _render(session, model=FP8) == FP8


@pytest.mark.asyncio
async def test_an_unknown_variant_in_easel_model_is_reported(comfy, tmp_path):
    async with _session(comfy, tmp_path, "krea2:light") as (read, write), \
            ClientSession(read, write) as session:
        await session.initialize()
        report = json.loads(await _call(session, "check_environment"))
        assert report["ready"] is False
        assert "no variant 'light'" in report["package"]
        assert "turbo_fp8_scaled, turbo_nvfp4" in report["package"]
