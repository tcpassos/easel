# Using a ComfyUI on the user's own computer

Use this path when the user wants to render locally, or when no cloud tools are
available. Nothing here costs money, so no price confirmation is needed, but the
downloads are large: say the total size before starting one.

## 1. Find the ComfyUI

Ask the user where ComfyUI is installed if you do not know. You need two things:

- the folder that contains `models/` (the ComfyUI base directory)
- the address it listens on, normally `http://127.0.0.1:8188`

Do not search the disk for it, and do not install ComfyUI yourself.

## 2. Download the models into it

Use the package's base config (the `comfyforge_config` path from `check_environment`),
plus any extras the user asked for, exactly as in the cloud path but without publishing:

```
npx comfyforge fetch <config> --out <ComfyUI base directory> --status
npx comfyforge fetch <config> --out <ComfyUI base directory>
```

`--status` first shows what is already there; the second command downloads only what
is missing. Files land in `models/<category>/`, where ComfyUI finds them.

A gated model needs `HF_TOKEN` in the user's environment, and a Civitai one needs
`CIVITAI_TOKEN`. Name the variable; never ask for the value in chat.

## 3. Custom nodes

`comfyforge fetch` downloads models and workflows, not custom nodes. If the package's
config lists `nodes`, tell the user which repositories to install (ComfyUI-Manager can
do it) and wait for them to restart ComfyUI. The default Anima package needs none.

## 4. Connect and prove it

The user starts ComfyUI. Then:

1. `connect` with the local address (or with no address, if it is the default).
2. `check_environment` until `ready` is true. `missing_node_types` names any custom
   node that is still not installed.
3. One test render, as in the main skill, before saying it is ready.

A render error that names a model file means that file is not in the folder ComfyUI
reads, or ComfyUI was started before the download finished: restart it.
