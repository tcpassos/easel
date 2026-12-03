"""The plugin's manifests, and the remote services it registers next to easel.

The plugin ships in two formats: Claude Code's (`.claude-plugin/`, `.mcp.json`), which
the Grok Build terminal also loads, and the Grok Build editor's (`.cursor-plugin/`,
`mcp.json`). Civitai and Hugging Face are each a server in those files plus a skill
folder with an `integration.json`, which the chat image reads to register the same
server with a list of allowed tools.
"""
import json
import re
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SERVERS = json.loads((PROJECT_ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
EDITOR_SERVERS = json.loads((PROJECT_ROOT / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]
INTEGRATIONS = sorted(p.parent.name for p in (PROJECT_ROOT / "skills").glob("*/integration.json"))


def test_the_integrations_are_found():
    assert INTEGRATIONS == ["civitai", "huggingface"]


@pytest.mark.parametrize("name", INTEGRATIONS)
def test_an_integration_has_its_server_and_its_skill(name):
    folder = PROJECT_ROOT / "skills" / name
    cfg = json.loads((folder / "integration.json").read_text(encoding="utf-8"))
    server = SERVERS[name]
    assert server["url"].startswith("https://")
    assert cfg["tools"] and all(isinstance(t, str) and t for t in cfg["tools"])
    # One variable holds the token for both uses: the plugin's header and the chat image.
    assert server["headers"]["Authorization"] == f"Bearer ${{{cfg['token_env']}:-}}"
    skill = (folder / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith(f"---\nname: {name}\n")
    assert (PROJECT_ROOT / ".agents" / "skills" / name / "SKILL.md").is_file()


def test_both_plugin_formats_describe_the_same_plugin():
    claude = json.loads((PROJECT_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    editor = json.loads((PROJECT_ROOT / ".cursor-plugin" / "plugin.json").read_text(encoding="utf-8"))
    for field in ("name", "version", "description", "license"):
        assert claude[field] == editor[field], field
    assert SERVERS.keys() == EDITOR_SERVERS.keys()
    for name, server in SERVERS.items():
        other = EDITOR_SERVERS[name]
        assert server.get("url") == other.get("url"), name
        assert server.get("command") == other.get("command"), name
    # Every placeholder in the editor's mcp.json is its plugin root or a declared variable.
    declared = set(editor["variables"]["properties"]) | {"CURSOR_PLUGIN_ROOT"}
    used = set(re.findall(r"\$\{(\w+)", (PROJECT_ROOT / "mcp.json").read_text(encoding="utf-8")))
    assert used <= declared, used - declared
