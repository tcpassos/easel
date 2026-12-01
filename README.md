# easel

Turn an idea from a chat into an image, through your own ComfyUI.

easel is an MCP server plus an agent skill. The agent imagines the scene, writes the
prompt and judges the result. easel gives it the three things it cannot do alone:
the prompt rules of the image model, a render through your workflow, and the image
back to look at.

Status: early. Renders against a real ComfyUI (a Runpod pod) work, and the Anima guide
was corrected from those renders. Only a handful of prompts have been tried, and the
skill has not yet been exercised end to end by an agent.

## How it fits together

| Part | Where | What it holds |
|---|---|---|
| Skill | `skills/generate-image/` | The working loop: when to ask, the scene sheet, rendering, comparing, revising. Names no model. |
| Skill | `skills/setup-environment/` | Getting a ComfyUI ready: build and publish the model config, create or start a cloud pod, connect, prove it with a test render, put it away. |
| Model package | `models/<name>/` | `guide.md` (how to prompt this model), `model.yaml` (slots, sizes, params), and the workflow. |
| Server | `src/easel/` | Loads the package, fills the workflow's slots, talks to ComfyUI over HTTP, stores generations. |
| Vocabulary | `vocabularies/<name>/` | The tags a tag-trained model knows, with post counts and aliases. A package names the one it uses; a prose-only model names none. |

Supporting another image model means adding a folder under `models/`. No server code
changes.

## Tools

| Tool | Purpose |
|---|---|
| `get_guide` | Start here: the model's prompt guide, sizes and params |
| `render` | Render one image; returns the file path, the seed and a preview |
| `get_generation` | Collect a slow render, or reopen an earlier generation with its prompt and scene |
| `check_environment` | Verify the package loads, ComfyUI answers and the workflow's nodes are installed; also reports what a machine needs to run the model |
| `connect` | Point easel at another ComfyUI, effective immediately and remembered across restarts |
| `check_tags` | Verify tags against the vocabulary the model was trained on; suggests the nearest real tags. For a known character, also returns series, appearance and usual outfit |
| `search_tags` | Find the tag for an idea, optionally narrowed by kind (character, pose, garment, ...) |

## Setup

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/) and a running ComfyUI.

```bash
uv sync --extra dev
uv run pytest
```

Use it from Claude Code as a plugin, loading this folder:

```bash
claude --plugin-dir .
```

Or register only the MCP server in any MCP client:

```json
{ "command": "uv", "args": ["run", "--project", "/path/to/easel", "python", "-m", "easel.server"] }
```

## Configuration

All through environment variables.

| Variable | Default | Meaning |
|---|---|---|
| `EASEL_COMFYUI_URL` | `http://127.0.0.1:8188` | Where ComfyUI answers by default. The `connect` tool overrides it at runtime |
| `EASEL_COMFYUI_AUTH` | empty | Value of the `Authorization` header, e.g. `Bearer <token>`. For a ComfyUI exposed on the internet |
| `EASEL_MODEL` | `anima` | Which folder under `models/` is active |
| `EASEL_MODELS_DIR` | `<repo>/models` | Where model packages live |
| `EASEL_VOCAB_DIR` | `<repo>/vocabularies` | Where tag vocabularies live |
| `EASEL_DATA_DIR` | `<repo>/data` | Where images and generation records are written |
| `EASEL_RENDER_WAIT` | `100` | Seconds one tool call waits before returning a "running" generation |

### Remote ComfyUI

A ComfyUI reachable from the internet (a cloud pod behind a proxy URL) lets anyone
with the address queue workflows and run custom-node code on that machine. Put it
behind a proxy that checks a credential, and give easel the same credential in
`EASEL_COMFYUI_AUTH`. Keep it in your environment, not in chat or in a committed file.
easel sends the credential only over HTTPS, or over plain HTTP to this machine.

easel waits for renders by polling with short requests, so proxies that cut long
connections (such as a 100-second limit) do not interrupt it.

## A model package

```
models/anima/
  model.yaml      slots, params, sizes, whether the model takes a negative prompt
  guide.md        how to write a prompt for this model
  generate.json   your workflow, exported from ComfyUI with "Export (API)"
  comfyforge.json the model files (and custom nodes) a machine must install to run it
```

A slot says where a value enters the workflow, in one of three forms:

```yaml
slots:
  positive: "67.value"                                # node id and input
  negative: { class_type: Text, input: value, title: NEGATIVE }   # anchor by node type
  seed: ["3.seed", "9.noise_seed"]                    # the same value in several nodes
```

A package is validated when it loads: a missing required slot, a slot that matches no
node, or an empty guide stops the server with a message naming the problem.

To use your own workflow, replace `generate.json`, point the slots at the nodes that
hold each literal value, and run `check_environment`.

## Rebuilding the Danbooru vocabulary

The data in `vocabularies/danbooru/` is generated and committed. Two scripts rebuild
parts of it from the public Danbooru API, one request per second:

```bash
uv run python scripts/build_taxonomy.py --discover   # show wiki pages and subsections
uv run python scripts/build_taxonomy.py              # taxonomy.json: the kind of each tag
# characters.json, from a local copy of the CC0 dataset isek-ai/danbooru-tags-2024 (sfw files)
uv run --with duckdb python scripts/build_characters.py --dump data/datasets/danbooru-tags-2024-sfw
# ... or from the API, for characters newer than the dataset
uv run python scripts/build_characters.py --top 500 --resume
```

`taxonomy.json` maps (wiki page, subsection) to a kind, and flags tags that appear on
the sexual wiki pages as `explicit` instead of giving them a kind of their own.

`characters.json` holds, per character, the appearance and clothing tags shared by
most of their pictures (all of them when built from the dataset, the 100 most recent
when built from the API). The sample is restricted to pictures of the
character alone and rated general, and only tags classed as appearance or ordinary
clothing are kept. Read the diff before committing a rebuild.
