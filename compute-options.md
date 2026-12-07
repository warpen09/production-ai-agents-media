# Compute Options: Local Hardware vs Nebius Cloud GPU

The course's default path is **Nebius Serverless AI** (Endpoints, Jobs, DevLabs,
Object Storage, Token Factory). This repo runs the course on **local hardware**
(Tiiny Pocket + the 5090 box, zero cloud spend). Both paths are first-class here:
local for daily work, Nebius for what local can't do (10-way parallel batch,
H100-class models) and for the capstone, which **must** run on Nebius Serverless AI
per the scoring criteria.

The full local mapping (module by module, homework by homework) lives in the Open
Notebook source "Local Alternative — Our Box Instead of Nebius"; this document is
the repo-side copy of the decisions, with the Nebius side added.

## Option A — Local (what this repo does)

Three lanes, all OpenAI-compatible:

| Lane | Hardware | Models |
|---|---|---|
| LLM (agent/judge) | 5090, llama.cpp | `Olares/unsloth/Qwen3.8-27B-GGUF:UD-Q4_K_XL` via Router |
| Image/video (heavy) | 5090, ComfyUI | FLUX.1-schnell, Wan 2.1 i2v (job queue + VRAM handoff) |
| Media (parallel) | Tiiny Pocket | Z-Image-Turbo, Qwen-Image-2.1, VoxCPM2 (TTS), AceStep-XL (music) |

Router (the only LLM gateway): `https://router.warpen09.olares.com/v1`

Course model → local equivalent:

| Course (Nebius) | Local |
|---|---|
| Sana (L40S endpoint) | FLUX.1-schnell via ComfyUI, or `tiiny/Tongyi-MAI/Z-Image-Turbo` via Router |
| Qwen-Image (H100) | `tiiny/abenzerps/Qwen-Image-2.1-Uncensored-Quantized` via Router |
| Z-Image-Turbo (H100) | `tiiny/Tongyi-MAI/Z-Image-Turbo` via Router |
| Wan2.1-T2V / Wan2.2-I2V (H100) | Wan 2.1 i2v 480p via ComfyUI (needs a start image) |
| Kokoro-82M / Chatterbox (TTS) | `tiiny/openbmb/VoxCPM2` or `tiiny/Qwen/Qwen3-TTS-12Hz-1.7B-Base` |
| ACE-Step 1.5 (music) | `tiiny/ACE-Step/AceStep-XL-Turbo` |
| Nebius Object Storage bucket | Local disk: `/opt/data/reports/YYYYMMDD/` |
| Nebius JupyterLab on GPU | Local venv + the notebooks in the course repo's `code/` dirs |
| Token Factory (LLM API) | Router `https://router.warpen09.olares.com/v1` |
| Spot GPUs / preemption | N/A — dedicated hardware; interruptions are the VRAM handoff instead |

Verified so far: **M1 L2** (`module1/l2-first-generation/`) and **HW1**
(`module1/hw1-gpu-media-worker/`) — both on the Pocket lane, seed determinism
verified by SHA-256, timings in `hw1_run.json`.

Key caveats (local):

1. **The VRAM handoff is the whole game.** Every ComfyUI job takes the 5090 LLM
   offline ~5–8 min (image) or more (video). Pocket-lane models run in parallel
   with the LLM — prefer them when the agent must keep talking.
2. **Serial vs parallel.** One 5090 = one heavy generation at a time. Parallelism
   comes from the Pocket lane. For HW3's "10 jobs in parallel": 5090 jobs serial,
   Pocket jobs parallel, reported honestly.
3. **Cost model.** No $/GPU-hour; the scarce resource is LLM uptime. Track
   "minutes of LLM downtime per accepted asset" as the cost metric.

## Option B — Nebius cloud (course default)

### Setup (once, before Module 1)

1. Join the **Nebius AI Builder Program** (<https://dev.nebius.com/builders>).
   Free: **$25 credits on joining, $50 more after Homework 2**. AI Cloud and
   Token Factory codes arrive in **separate emails**; use the AI Cloud code for
   GPU workloads.
2. Create a **Nebius AI Cloud account** (<https://console.nebius.com/>) following
   the promo-code email. The course promo code works **without a bank card**.
3. Apply the AI Cloud promo code: console → **Billing** → **Apply promo code**.
   Balance appears in the transactions list. Apply it **before it expires**.
4. Clone the course repo and set up `uv` (installs Python 3.12 for you):
   `uv sync --extra notebooks`.
5. **Module 2+**: create a **Token Factory API key**
   (<https://docs.tokenfactory.nebius.com/quickstart>) into `code/.env` as
   `NEBIUS_API_KEY`.
6. **Module 2+**: an **Object Storage bucket** for inputs/outputs (Jobs mount it
   at `/data` with `--volume "$BUCKET:/data:rw"`).

### The three primitives

| Primitive | What it is | Billing |
|---|---|---|
| **Endpoint** | long-running container serving HTTP at a URL (serving) | per second while `RUNNING`, idle or not — **stop it after every lesson** |
| **Job** | one-shot batch container; stops by itself | per second while running; `--timeout` (min 1h) is the hard stop |
| **DevLab** | JupyterLab on a GPU VM (develop/debug) | GPU while running **+ disk until deleted**; can't be preemptible |

Serverless AI is in **Preview** and has no SLA. Custom images must be
`linux/amd64`.

### Model templates (1-click, from the Serverless AI Cookbook)

| Task | Model | GPU |
|---|---|---|
| Text-to-image | Sana | L40S (default path) |
| Text-to-image | Qwen-Image | H100 |
| Text-to-image | Z-Image-Turbo | H100 |
| Image editing | Qwen-Image-Edit-2511 | H100 |
| Text-to-video | Wan2.1-T2V-1.3B | H100 |
| Image-to-video | Wan2.2-I2V-A14B | H100 |
| Text-to-speech | Kokoro-82M | L40S |
| Text-to-speech | Chatterbox | H100 |
| Text-to-music | ACE-Step 1.5 | H100 |

Each template has a console "Create Endpoint" link; templates deploy as
preemptible by default.

### LLM lane: Nebius Token Factory

OpenAI-compatible API — PydanticAI (or any OpenAI SDK) just points `base_url` at
`https://api.tokenfactory.nebius.com/v1/` with `NEBIUS_API_KEY`. The course's
MediaFactory reference spec uses `openai/gpt-oss-120b` for the planner.

### Cost guardrails

- **Stop or delete every Endpoint, Job and DevLab when done — even after a failed
  run.** A forgotten Endpoint bills while `RUNNING`.
- Jobs: always `--platform` + `--preset` (so you know what you pay for),
  `--timeout`, `--restart-policy never`.
- Price flags don't mix: `--preemptible` needs `--follows-spot-price` (or a
  pricing-policy id); `--on-demand` combines with neither.
- **Spot can exceed the regular price**, even mid-run; check today's spot price
  before submitting: `curl -s https://api.nebius.cloud/billing/v1alpha1/spot-price`.
- A preempted Job ends in `ERROR` and is **not retried** — rerun with the same
  `run_id` (the M3 resume pattern).
- No preemptible GPU available → the Job sits in `PROVISIONING` then `ERROR`
  (`NotEnoughResources`); recreate with `--on-demand`.
- **HW3 quota**: at least **10 preemptible VMs + 10 disks** (and matching
  allocations) in your region; a new account starts lower — request the increase
  early.
- Cleanup check: `nebius ai job list && nebius ai endpoint list && nebius ai devlab list`.

### Quickstart

```bash
# Endpoint: open the template's console link (see table), wait for RUNNING,
# copy URL + token into code/.env (IMAGE_ENDPOINT / VIDEO_ENDPOINT / VIDEO_TOKEN)
nebius ai endpoint list

# Job (from lesson 1.4; --dry-run validates without creating):
nebius ai job create --dry-run --name "$RUN_ID" --image "$WORKER_IMAGE" \
  --platform gpu-h100-sxm --preset 1gpu-16vcpu-200gb \
  --disk-size 500Gi \
  --preemptible --follows-spot-price \
  --timeout 2h --restart-policy never \
  --volume "$BUCKET:/data:rw" \
  --container-command bash --args "-c 'python /app/batch_inference.py ...'"
nebius ai job get <job_ID>
nebius ai job logs <job_ID> --follow
nebius ai job cancel <job_ID>     # stop a run you no longer want
```

## Which to use when

| Module | Local | Nebius |
|---|---|---|
| **M1** | ✅ done: L2 + HW1 (Pocket lane). ComfyUI lane covers the heavy models | official path; H100-class models; per-second billing to measure in L5 |
| **M2** | course code runs offline with `--fake` (no GPU at all); live run = Router as LLM + MCP wrapper over `comfy_submit.py` / Pocket models (the course's `mcp_server.py` is the template) | Sana + Wan2.2 Endpoints + Token Factory, exactly as the lessons show |
| **M3** | serial 5090 + parallel Pocket; simulate interruption by killing the monitor mid-run | **HW3 needs 10 parallel Jobs** — Nebius; spot savings measured for real |
| **M4** | judge/golden-set/MLflow all work locally; LoRA (4.2) in ComfyUI with the same regression gate | LoRA as a Nebius Job; MLflow + SLOs unchanged |
| **Capstone** | the differentiator story ("one 5090 + a Pocket, zero cloud spend"), not the submission runtime | **required**: the capstone must run on Nebius Serverless AI (scoring criterion) |

**Recommendation — hybrid.** Local for everything interactive (zero cost, no
billing anxiety, Pocket lane parallel with the LLM); Nebius for HW3's batch
scale, the capstone, and anything that needs H100-class models or 10-way
parallelism. Keep both cost models in the write-ups: local = LLM-downtime
minutes per accepted asset; Nebius = $/asset with the startup/load/marginal
split the course teaches.
