"""Generated images over HTTP, behind signed URLs.

When easel runs on another machine, `image_path` names a file the user cannot open.
With the HTTP transport and `EASEL_PUBLIC_URL` set, each result also carries an
`image_url` that serves the full image from `/images/<file>`.

A browser does not send an `Authorization` header when it opens a link or shows an
`<img>`, so these URLs carry their own credential: `?sig=` is an HMAC of the file name.
The signing key is derived from the HTTP token, so a URL never reveals the token and
a new token invalidates every URL handed out before. Without a token (a server bound
to loopback), the route needs no signature, the same trust as the MCP endpoint.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote

#: Path prefix of the route.
PREFIX = "/images/"

#: The only file names the route serves: what `generate.finish` writes. No separators,
#: no dots before the extension, so nothing outside the images folder can be named.
_NAME = re.compile(r"^[A-Za-z0-9_-]{1,100}\.(png|jpe?g|webp|gif)$")

_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
          "webp": "image/webp", "gif": "image/gif"}


def signing_key(token: str) -> bytes:
    """A key for image URLs, derived from the HTTP token. Empty without a token."""
    if not token:
        return b""
    return hmac.new(token.encode(), b"easel image urls v1", hashlib.sha256).digest()


#: Letters and digits of a signature: none that reads like another (no 0/o, 1/l/i).
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def sign(name: str, key: bytes) -> str:
    """A short signature in three groups, like `k3fw-9xqp-m2ta`.

    The URL is copied into the chat by a language model, and a model drops or swaps a
    character of a long run of hex now and then (seen on a pod: 31 of 32 characters,
    and the chat showed "Image unavailable"). Twelve characters in groups survive that
    copy far better, and their ~59 bits are still far out of reach of guessing over
    HTTP."""
    number = int.from_bytes(hmac.new(key, name.encode(), hashlib.sha256).digest()[:8], "big")
    chars = []
    for _ in range(12):
        number, index = divmod(number, len(_ALPHABET))
        chars.append(_ALPHABET[index])
    return "-".join("".join(chars[i:i + 4]) for i in range(0, 12, 4))


def _sign_v1(name: str, key: bytes) -> str:
    """The signature of URLs handed out before `sign` was shortened. Still accepted,
    so the images of an older conversation keep showing."""
    return hmac.new(key, name.encode(), hashlib.sha256).hexdigest()[:32]


def url_for(image_path: str, public_url: str, key: bytes) -> str | None:
    """The URL that serves a saved image, or None for a file the route would refuse."""
    name = Path(image_path).name
    if not _NAME.fullmatch(name):
        return None
    url = f"{public_url.rstrip('/')}{PREFIX}{quote(name)}"
    return f"{url}?sig={sign(name, key)}" if key else url


class ImageRoute:
    """ASGI app serving `GET /images/<file>` from one folder."""

    def __init__(self, images_dir: Path, key: bytes) -> None:
        self.images_dir = images_dir
        self.key = key

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        status, headers, body = self._respond(scope)
        await send({"type": "http.response.start", "status": status, "headers": [
            (b"content-length", str(len(body)).encode()), *headers]})
        await send({"type": "http.response.body",
                    "body": b"" if scope.get("method") == "HEAD" else body})

    def _respond(self, scope: dict[str, Any]) -> tuple[int, list[tuple[bytes, bytes]], bytes]:
        text = [(b"content-type", b"text/plain")]
        if scope.get("method") not in ("GET", "HEAD"):
            return 405, [*text, (b"allow", b"GET, HEAD")], b"method not allowed"
        name = scope["path"][len(PREFIX):]
        match = _NAME.fullmatch(name)
        if not match:
            return 404, text, b"not found"
        if self.key:
            query = parse_qs(scope.get("query_string", b"").decode("latin-1"))
            given = (query.get("sig") or [""])[0]
            if not any(hmac.compare_digest(given.encode(), good.encode())
                       for good in (sign(name, self.key), _sign_v1(name, self.key))):
                return 403, text, b"forbidden"
        path = self.images_dir / name
        if not path.is_file():
            return 404, text, b"not found"
        kind = _TYPES[match.group(1).lower()]
        return 200, [(b"content-type", kind.encode()),
                     (b"cache-control", b"private, max-age=86400"),
                     (b"x-content-type-options", b"nosniff")], path.read_bytes()
