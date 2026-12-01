"""The streamable HTTP transport: the token gate, and the real server driven over HTTP."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

from easel import http

TOKEN = "test-token-0123456789abcdef"


async def _ok_app(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


def test_exposed_bind_needs_a_token():
    with pytest.raises(http.HttpConfigError, match="EASEL_HTTP_TOKEN is not set"):
        http.check_config("0.0.0.0", "")
    http.check_config("127.0.0.1", "")  # loopback alone is allowed
    http.check_config("0.0.0.0", TOKEN)


def test_short_token_is_refused():
    with pytest.raises(http.HttpConfigError, match="shorter than"):
        http.check_config("127.0.0.1", "short")


@pytest.mark.asyncio
@pytest.mark.parametrize("header, status", [
    (None, 401),
    ("Bearer wrong-token-0123456789abcdef", 401),
    (TOKEN, 401),                       # the scheme is part of the match
    (f"Bearer {TOKEN}", 200),
])
async def test_middleware_checks_the_bearer_token(header, status):
    app = http.BearerTokenMiddleware(_ok_app, TOKEN)
    headers = {"Authorization": header} if header else {}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test") as client:
        response = await client.get("/mcp", headers=headers)
    assert response.status_code == status
    if status == 401:
        assert TOKEN not in response.text
        assert response.headers["www-authenticate"].startswith("Bearer")


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _env(tmp_path, **extra) -> dict[str, str]:
    return dict(os.environ, EASEL_DATA_DIR=str(tmp_path / "data"), EASEL_MODEL="anima",
                EASEL_COMFYUI_URL="http://127.0.0.1:9", EASEL_TRANSPORT="http", **extra)


def test_exposed_server_without_token_does_not_start(tmp_path):
    env = _env(tmp_path, EASEL_HTTP_HOST="0.0.0.0", EASEL_HTTP_PORT=str(_free_port()))
    env.pop("EASEL_HTTP_TOKEN", None)
    done = subprocess.run([sys.executable, "-m", "easel.server"], env=env, cwd=str(tmp_path),
                          capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode != 0 and "EASEL_HTTP_TOKEN" in done.stderr


@pytest.fixture
def http_server(tmp_path):
    port = _free_port()
    env = _env(tmp_path, EASEL_HTTP_HOST="127.0.0.1", EASEL_HTTP_PORT=str(port),
               EASEL_HTTP_TOKEN=TOKEN)
    proc = subprocess.Popen([sys.executable, "-m", "easel.server"], env=env, cwd=str(tmp_path),
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            break
        except OSError:
            if proc.poll() is not None:
                pytest.fail(proc.stderr.read().decode())
            time.sleep(0.2)
    else:
        proc.kill()
        pytest.fail("the HTTP server did not start listening")
    yield f"http://127.0.0.1:{port}/mcp"
    proc.terminate()
    proc.wait(timeout=10)


@pytest.mark.asyncio
async def test_tools_over_http_with_token(http_server):
    client = create_mcp_http_client(headers={"Authorization": f"Bearer {TOKEN}"})
    async with client, streamable_http_client(http_server, http_client=client) as streams, \
            ClientSession(streams[0], streams[1]) as session:
        await session.initialize()
        tools = {tool.name for tool in (await session.list_tools()).tools}
        assert {"get_guide", "render", "connect"} <= tools
        guide = (await session.call_tool("get_guide", {})).content[0].text
        assert "# Model: anima" in guide


@pytest.mark.asyncio
async def test_http_without_token_is_refused(http_server):
    async with httpx.AsyncClient() as client:
        response = await client.post(http_server, json={
            "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert response.status_code == 401
