---
name: setup-environment
description: Get a ComfyUI ready for easel to render with, and put it away afterwards. Use when the user asks to set up, prepare, start, launch, stop or shut down the image-generation environment or a GPU pod; when they want to add a model or LoRA to it; or when they ask for an image and easel's check_environment says no ComfyUI is ready.
---

# Set up the rendering environment

You get one ComfyUI into a state where easel can render with it: the model files
installed, the machine running, easel connected and a test render done. Then you hand
over to the `generate-image` skill. When the work is finished you put the machine away.

Three tools do the work. You only sequence them:

- **easel** (`check_environment`, `connect`, `render`) says what the model needs and
  whether a ComfyUI is ready.
- **comfyforge** (a CLI: `npx comfyforge ...`) turns a list of models into a published
  config that a cloud machine installs from.
- **Runpod's MCP tools** create, start, stop and terminate the cloud machine. If the
  Runpod plugin's own skills are available (`runpod-mcp`, `runpod-pod-deploy`), load
  them before the first Runpod call and follow their rules too.

If comfyforge or the Runpod tools are missing, say which one, and offer the local path
in [local.md](local.md).

## 1. Read the state before changing anything

Make these reads first, every time:

1. `check_environment`. Note `ready`, `comfyui_url`, and the `requirements` block
   (VRAM, disk sizes, and the path of the package's base comfyforge config).
2. If the Runpod tools are present, list the pods. Only pods whose name starts with
   `easel-` are yours to consider.

Then take exactly one path:

| What you found | Path |
|---|---|
| `ready` is true | Nothing to set up. Say so and stop, unless the user wants a different model or extra files |
| A stopped `easel-` pod exists | Step 5, **start** it. Its volume already holds the models |
| No usable pod, Runpod tools present | Steps 2 to 6, **create** one |
| The user wants their own computer, or there are no Runpod tools | [local.md](local.md) |

## 2. Find out what will be created

The base config installs the package's default model. Ask one question, and only if
the request leaves it open: does the user need anything beyond the default — another
model version, LoRAs, extra models? For each extra you need its download URL and the
ComfyUI folder it belongs in (`loras`, `diffusion_models`, `vae`, ...).

Do not ask about GPUs, disks or data centers. Those come from the reads.

## 3. Build and publish the config

Start from the package's base config (the `comfyforge_config` path from step 1):

```
npx comfyforge init --no-interactive --from <base config> -o <work dir>/config.json \
    --model "loras=<url>" --model "diffusion_models=<url>#<filename>"
npx comfyforge publish <work dir>/config.json --json
```

With no extras, publish the base config as it is. Keep the `url` and `expiresAt` from
the JSON output; the URL is what the machine installs from.

- Never put a token in a model URL. `publish` refuses a config that embeds one; do not
  pass `--allow-secrets`. A gated or private model needs `HF_TOKEN` or `CIVITAI_TOKEN`
  set on the machine by the user.
- Add the size of the extras to the volume size from `requirements`.

## 4. Choose the machine and get a yes

Read GPU stock and price for pods now; never quote a price from memory. Pick the
cheapest GPU in stock that has at least `min_vram_gb` of VRAM and satisfies the image's
CUDA floor (see [troubleshooting.md](troubleshooting.md) for the image tags).

Then show the user, in one message: the GPU, its price per hour, the two disk sizes,
the data center, and their account balance. **Create nothing until they say yes.** This
holds even when they asked for the environment in the first place: the request is not
the approval of a price they have not seen.

## 5. Create or start, then wait for ComfyUI

**Create** with:

- name `easel-<model>` (add a short suffix if that name is taken)
- image `tcpassos/comfyui-cloud:latest`, CUDA floor 13.0
- env `CONFIG_URL` = the published URL, and `INSTALL_SAGE=false` unless the user's
  workflow needs SageAttention
- port `8188/http` only
- container disk and a persistent volume at `/workspace`, sized from step 3
- the temporary entrypoint workaround from [troubleshooting.md](troubleshooting.md),
  while it is still listed there as needed

**Start** a stopped pod with the start action instead. If the start is refused because
the GPU is gone, tell the user and offer to create a new pod; do not delete the old one.

The pod's address is `https://<pod id>-8188.proxy.runpod.net`. Call `connect` with it
straight away, then call `check_environment` until `ready` is true. A pod that reports
RUNNING is not a ComfyUI that is up: the first boot downloads the models.

- Wait with patience, not with a second pod. Never create another machine because the
  first is slow.
- If it is not ready after about ten minutes, read the pod's **container** logs (not
  the system logs, which are only image-pull noise), find the failing line, and use
  [troubleshooting.md](troubleshooting.md). Report the cause; do not guess.

## 6. Prove it, then hand over

Render one small test image with `render` and look at it. Only then tell the user the
environment is ready, with:

- the pod id and name, the GPU, and the price per hour that is now running
- the ComfyUI address, and that it is public and unauthenticated while the pod is on
- what to do next: ask for an image

From here the `generate-image` skill takes over.

## 7. Put it away

When the user says they are done, or asks to stop or shut down, offer the three states
and what each one means, then do the one they choose and confirm it with a fresh read:

| State | GPU charge | Models on the volume | Coming back |
|---|---|---|---|
| Keep running | continues | kept | immediate |
| Stop | ends | kept, disk still billed at the stopped rate | start it; may fail if the GPU was taken |
| Terminate | ends | **deleted** | create again, models download again |

After a stop or terminate, call `connect` with no address so easel returns to its
default ComfyUI.

If you created or started a pod in this conversation and the conversation is ending
without the user choosing, say plainly that it is still running and what it costs per
hour. Never leave that unsaid.

## Rules that always hold

- Stop, start, change or terminate only a pod you created or started in this
  conversation, or one the user named. A pod you merely found by listing is not yours,
  whatever its name.
- Every create needs the user's yes to the quoted price.
- Never ask for a token, key or password in chat, and never print one. If a credential
  is missing, name the environment variable the user must set.
- Connect only to an address the user gave you or to a machine started for them in
  this conversation.
- State what you verified and what you did not. "Ready" means a test image rendered.
