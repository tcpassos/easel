"""The image route: signed URLs, and nothing outside the images folder."""
from __future__ import annotations

import httpx
import pytest

from easel import images

KEY = images.signing_key("test-token-0123456789abcdef")


def _client(tmp_path, key=KEY) -> httpx.AsyncClient:
    app = images.ImageRoute(tmp_path / "images", key)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.fixture
def saved(tmp_path):
    folder = tmp_path / "images"
    folder.mkdir()
    (folder / "20261201-120000-ab12.png").write_bytes(b"\x89PNG fake")
    (tmp_path / "secret.png").write_bytes(b"outside")
    return folder / "20261201-120000-ab12.png"


def test_url_for_signs_the_file_name(saved):
    url = images.url_for(str(saved), "https://pod-8765.proxy.runpod.net/", KEY)
    assert url == ("https://pod-8765.proxy.runpod.net/images/20261201-120000-ab12.png"
                   f"?sig={images.sign(saved.name, KEY)}")
    assert images.url_for(str(saved), "http://127.0.0.1:8765", b"").endswith(".png")
    assert images.url_for("/data/notes.txt", "http://x", KEY) is None


def test_key_depends_on_the_token():
    assert images.signing_key("") == b""
    assert images.signing_key("a" * 24) != images.signing_key("b" * 24)


@pytest.mark.asyncio
async def test_signed_url_serves_the_image(tmp_path, saved):
    async with _client(tmp_path) as client:
        ok = await client.get(f"/images/{saved.name}", params={"sig": images.sign(saved.name, KEY)})
        head = await client.head(f"/images/{saved.name}", params={"sig": images.sign(saved.name, KEY)})
    assert ok.status_code == 200 and ok.content == b"\x89PNG fake"
    assert ok.headers["content-type"] == "image/png"
    assert head.status_code == 200 and head.content == b""


@pytest.mark.asyncio
@pytest.mark.parametrize("path, params, status", [
    ("/images/20261201-120000-ab12.png", {}, 403),
    ("/images/20261201-120000-ab12.png", {"sig": "0" * 32}, 403),
    ("/images/missing.png", {"sig": images.sign("missing.png", KEY)}, 404),
    ("/images/..%2Fsecret.png", {"sig": images.sign("../secret.png", KEY)}, 404),
    ("/images/sub/secret.png", {"sig": images.sign("sub/secret.png", KEY)}, 404),
    ("/images/generation.json", {"sig": images.sign("generation.json", KEY)}, 404),
])
async def test_route_refuses(tmp_path, saved, path, params, status):
    async with _client(tmp_path) as client:
        response = await client.get(path, params=params)
    assert response.status_code == status
    assert b"outside" not in response.content


@pytest.mark.asyncio
async def test_without_a_key_no_signature_is_needed(tmp_path, saved):
    async with _client(tmp_path, key=b"") as client:
        response = await client.get(f"/images/{saved.name}")
        posted = await client.post(f"/images/{saved.name}")
    assert response.status_code == 200
    assert posted.status_code == 405
