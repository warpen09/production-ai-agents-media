# Production AI Agents for Generative Media — local run

DataTalksClub course (cohort 2026), run **entirely on local hardware** —
Tiiny Pocket + the 5090 box, zero cloud spend. The course's Nebius serverless
GPU path is mapped onto our own box (see the Open Notebook source
"Local Alternative — Our Box Instead of Nebius").

**[Compute options: local vs Nebius cloud](compute-options.md)** — both paths
side by side: local for daily work (zero spend), Nebius for what local can't
do (10-way parallel batch, H100-class models) and for the capstone, which must
run on Nebius Serverless AI.

## The three local lanes

| Lane | Hardware | Models |
|---|---|---|
| LLM (agent/judge) | 5090, llama.cpp | `Olares/unsloth/Qwen3.8-27B-GGUF:UD-Q4_K_XL` via Router |
| Image/video (heavy) | 5090, ComfyUI | FLUX.1-schnell, Wan 2.1 i2v (job queue + VRAM handoff) |
| Media (parallel) | Tiiny Pocket | Z-Image-Turbo, Qwen-Image-2.1, VibeVoice-1.5B (multi-speaker TTS), AceStep-XL (music) |

Router (the only LLM gateway): `https://router.warpen09.olares.com/v1`

## Status

- [x] **M1 L2 — First Media Generation** (`module1/l2-first-generation/`)
      Z-Image-Turbo on the Pocket; all four consistency experiments + practice;
      seed determinism verified by SHA-256. Notes, metrics, share card inside.
- [ ] **M1 L3–L5** — containers, serving vs batch, measuring costs (mapping done,
      notes pending)
- [x] **HW1 — GPU Media Worker** (due Mon 30 Nov 23:59 UTC) — done 2026-11-27 on
      the Pocket: 10 Z-Image-Turbo cards + 10 VoxCPM2 greetings in one run,
      L5-style timing split, API breakeven computed; answers in
      `module1/hw1-gpu-media-worker/hw1_answers.md`
- [x] **M1 Option 2 — Kids Comic + Bedtime Audiobook** (`module1/option2-kids-comic-audiobook/`)
      *The Three Lanterns*: 25-panel comic PDF (9 Pepper & Carrot-style pages) +
      full-cast bedtime audiobook, two-path pipeline (local $0 / Nebius
      cost-aware, $25 class budget guard). Personalizable per child.
- [ ] M2–M4, HW2, HW3, capstone (Jan 2027)

## Key local findings so far

1. **The Router contract for `tiiny/.../Z-Image-Turbo` has no `seed` field** and
   refuses to pass one through (HTTP 422 `media_input_unsupported`). The Pocket's
   **native** OpenAI-compatible API (`http://192.168.190.177/v1/images/generations`)
   accepts `seed` fine — use it directly for any seed-dependent work.
2. **Seed determinism holds**: same prompt + same seed → byte-identical PNGs
   (same SHA-256 across calls); different seed → different image; no seed →
   random each call. ~49.3 s per 1024×1024 image on the Pocket.
3. **Character consistency with a fixed seed is strong**: a fox described once
   kept its fur, spectacles, scarf, build and art style across snow vs beach
   scenes (seed 7); only environment, props and minor pose details changed.
4. **Pocket VibeVoice-1.5B multi-speaker TTS** (`/v1/audio/speech`): accepts
   `{model, input, speed}`; `<|speaker 1|>..4|>` tags give up to 4 distinct
   stable voices per call (fixed slot → fixed voice, so per-character voices
   stay consistent across a whole book). `reference_audios` is accepted but
   silently **ignored** — no zero-shot cloning in this build. ~3–15 s per
   scene, zero cost (see `module1/option2-kids-comic-audiobook/`).

## Run folders

Working runs live in `/opt/data/reports/YYYYMMDD/` on the box; this repo is the
follow-along copy (notes, metrics, scripts, key outputs).
