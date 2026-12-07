# Homework 1 — GPU Media Worker (local run)

**Run:** 2026-11-27 20:19–20:30 UTC, one session, Tiiny Pocket (local "endpoint").
**Assets:** 10 images (`hw1_card_01..10.png`) + 10 voice greetings
(`hw1_voice_01..10.wav`). Raw timings: `hw1_run.json`.

## The run, L5-style split

| Phase | Image lane (Z-Image-Turbo) | Voice lane (VoxCPM2) |
|---|---|---|
| Fixed cost per run (startup + model load) | 3.43 s | 9.53 s |
| Per-asset (median of 10) | 49.77 s | 2.88 s |
| Per-asset (min–max) | 49.64–56.26 s (first call = warm) | 2.47–3.52 s |
| Fixed cost amortized at N=1000 | 0.003 s/asset | 0.010 s/asset |

Total wall clock for 20 assets: ~10.3 min, no LLM downtime (Pocket lane runs
parallel to the 5090 LLM).

## Answers

**Q1. What is the creative idea behind your asset? Why did you choose this topic?**
A holiday card series starring one recurring character — a small red fox with
round spectacles and a green scarf — in ten different holiday scenes, each with
a matching spoken greeting. I chose it because it turns the course's "consistent
media" problem into something concrete: one character description plus one fixed
seed (7) must carry the identity across ten scenes, and it's something I can
actually send to family this season.

**Q2. Which model did you used?**
`Tongyi-MAI/Z-Image-Turbo` (6B open model) for the images and `openbmb/VoxCPM2`
for the voice — both served by the Tiiny Pocket through its native
OpenAI-compatible API.

**Q3. Which modality?**
Image (10) + Speech (10).

**Q4. How did you run it?**
Endpoint — a persistent model server on my own hardware (the Pocket serves
OpenAI-compatible HTTP endpoints, the local equivalent of a Nebius Endpoint),
called from a script on the box.

**Q5. Which GPU did you run on?**
Other — Tiiny Pocket NPU (edge NPU, 100-unit budget; the image model costs 23
units, the TTS model 7).

**Q6. What was your median generation time per media asset, in seconds?**
Image: **49.77 s** (median of 10). Voice: **2.88 s** (median of 10).

**Q7. What is your projected cost per asset at N = 1000, in USD?**
On my own hardware: **$0 cloud spend** — 1000 images ≈ 13.8 h of NPU time.
Compared against a per-call API for the *same model*: fal.ai prices
Z-Image-Turbo at $0.005/megapixel ≈ **$0.0052 per 1024×1024 image**, Replicate
at $0.0025. Per-call pricing is flat, so at N = 1000 the cost per asset stays
≈ **$0.0052 (fal)** or **$0.0025 (Replicate)**; the fixed startup + model-load
cost amortizes to ~0.003 s/asset and is negligible either way.

## Notes / honest caveats

- The course assumes Nebius; every Nebius concept maps to local hardware
  (see repo README + the "Local Alternative" notebook source).
- The Router contract for `tiiny/.../Z-Image-Turbo` has no `seed` field and
  refuses to forward one (HTTP 422) — the Pocket's native API accepts `seed`
  directly, so all seed-dependent calls went to `http://192.168.190.177/v1`.
- Voice endpoint: `POST /v1/audio/speech` with `{model, input}` only — the
  `voice` parameter is not supported (HTTP 400 when sent).
- All 10 images are unique (different scenes, same seed 7, same character
  description); seed determinism was verified separately in the L2 folder
  (same prompt + seed → identical SHA-256).
