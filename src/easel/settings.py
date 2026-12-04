"""Plugin settings, read from environment variables.

Every path is absolute. An MCP server is started by its client with a working
directory that is usually NOT the project root, so nothing here may depend on cwd.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _path(var: str, default: Path) -> Path:
    raw = os.environ.get(var, "").strip()
    return Path(raw).expanduser().resolve() if raw else default


def _optional_path(var: str) -> Path | None:
    raw = os.environ.get(var, "").strip()
    return Path(raw).expanduser().resolve() if raw else None


@dataclass(frozen=True)
class PluginSettings:
    comfyui_url: str
    #: Value of the Authorization header sent to ComfyUI, e.g. "Bearer <token>" or
    #: "Basic <base64>". Empty for a local ComfyUI. Needed for one exposed on the
    #: internet (a cloud pod), which must sit behind a proxy that checks it.
    comfyui_auth: str
    models_dir: Path
    data_dir: Path
    model: str
    #: Seconds one tool call waits for a render before handing back a "running" generation.
    #: Kept under typical MCP client tool timeouts; `get_generation` resumes the wait.
    render_wait: float
    #: "stdio" (the default: the MCP client starts easel itself) or "http" (streamable
    #: HTTP, for a client on another machine; see easel.http).
    transport: str = "stdio"
    http_host: str = "127.0.0.1"
    http_port: int = 8765
    #: Bearer token every HTTP request must carry. Required unless bound to loopback.
    http_token: str = ""
    #: Address the HTTP server is reached at from outside (e.g. the Runpod proxy URL).
    #: When set, results carry an `image_url` next to `image_path`.
    public_url: str = ""
    #: ComfyUI's `models` folder as easel sees it, when both share a disk (e.g.
    #: /workspace/models in easel-stack). Unset, `install_file` is not available.
    comfyui_models_dir: Path | None = None
    #: ComfyUI's `output` folder as easel sees it, when both share a disk. When set,
    #: the image ComfyUI saved there gets the same Civitai metadata as easel's copy.
    comfyui_output_dir: Path | None = None
    #: Largest file `install_file` downloads, in MB.
    install_max_mb: int = 8192
    #: A variant of the model package, from `EASEL_MODEL=<package>:<variant>`. Empty
    #: lets easel pick: the first variant whose files ComfyUI has, else the first.
    variant: str = ""

    @property
    def images_dir(self) -> Path:
        return self.data_dir / "images"

    @property
    def generations_dir(self) -> Path:
        return self.data_dir / "generations"


def load_settings() -> PluginSettings:
    model, _, variant = os.environ.get("EASEL_MODEL", "anima").strip().partition(":")
    return PluginSettings(
        comfyui_url=os.environ.get("EASEL_COMFYUI_URL", "http://127.0.0.1:8188").strip(),
        comfyui_auth=os.environ.get("EASEL_COMFYUI_AUTH", "").strip(),
        models_dir=_path("EASEL_MODELS_DIR", PROJECT_ROOT / "models"),
        data_dir=_path("EASEL_DATA_DIR", PROJECT_ROOT / "data"),
        model=model.strip(),
        variant=variant.strip(),
        render_wait=float(os.environ.get("EASEL_RENDER_WAIT", "100")),
        transport=os.environ.get("EASEL_TRANSPORT", "stdio").strip().lower() or "stdio",
        http_host=os.environ.get("EASEL_HTTP_HOST", "127.0.0.1").strip() or "127.0.0.1",
        http_port=int(os.environ.get("EASEL_HTTP_PORT", "8765")),
        http_token=os.environ.get("EASEL_HTTP_TOKEN", "").strip(),
        public_url=os.environ.get("EASEL_PUBLIC_URL", "").strip().rstrip("/"),
        comfyui_models_dir=_optional_path("EASEL_COMFYUI_MODELS_DIR"),
        comfyui_output_dir=_optional_path("EASEL_COMFYUI_OUTPUT_DIR"),
        install_max_mb=int(os.environ.get("EASEL_INSTALL_MAX_MB", "8192")),
    )
