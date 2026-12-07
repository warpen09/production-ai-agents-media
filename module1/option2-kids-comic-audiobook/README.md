# M1 Option 2 — Kids Comic + Bedtime Audiobook (The Three Lanterns)

A durable, two-path pipeline that turns a short story into:

1. **A comic book PDF** — 25 panels on 9 Pepper & Carrot-style pages
   (wide/small grids, full-page splashes, "break the frame" dynamic panels,
   caption boxes + speech bubbles added in layout — no text baked into the art).
2. **A full-cast bedtime audiobook** — every character has their own voice,
   gentle pacing (0.9× speed, 1.5s scene breaths, fade in/out), mp3 + wav master.

The first option in this module is the fox card/greeting worker
(`hw1-gpu-media-worker/`); this is the **second option** — same local
hardware, a different product.

## The story

*The Three Lanterns* — a bedtime adventure about kindness, courage, and
staying together. Two kids (Vivian 9, Nathaniel 10) follow their alchemist
father's letter across three lantern-lit towns. 25 scenes, 9 comic pages,
~14 minutes of audio.

## The two paths (same pipeline, different backends)

| Stage | Local (default, $0) | Nebius (cost-aware upgrade) |
|---|---|---|
| Image | 5090 ComfyUI FLUX.1-schnell (25 panels, done) | `gpt-image-1` — hero panels / weak-panel re-rolls, ~$0.04–0.26 each |
| TTS | Tiiny Pocket **VibeVoice-1.5B** multi-speaker (4 slots) | `gpt-4o-mini-tts` — 15+ named voices, true full cast, ~$0.20/book |
| LLM (story adaptation) | Router Qwen3.8-27B | `gpt-5-mini` |
| PDF | Stirling-PDF (Olares), headless-Chromium (CDP) fallback | — |

**Class budget: $25 total.** Every Nebius call goes through
`pipeline/budget.py` (estimate-first ledger, hard stop at the limit, 80%
warning). Local spend is $0 by construction. A full 25-panel Nebius book is
~$4.20 (images) + ~$0.20 (TTS) — so the budget comfortably covers a few
premium books plus the rest on local, or all-local for the whole class.

## Run it

```bash
cd module1/option2-kids-comic-audiobook

# full run, local backend (default): audio -> mix -> comic pdf
python3 pipeline/run_pipeline.py all

# individual stages (idempotent — existing outputs are skipped)
python3 pipeline/run_pipeline.py tts
python3 pipeline/run_pipeline.py mix
python3 pipeline/run_pipeline.py comic

# Nebius TTS (true full cast): set NEBIUS_API_KEY, then
#   config.yaml: tts_backend: nebius
#   (delete out/three-lanterns/scene_*.wav first to force regeneration)
```

Outputs land in `out/three-lanterns/`: `audiobook.mp3`,
`audiobook_master.wav`, `comic.pdf`, `comic.html`, per-scene wavs,
`budget_ledger.json` (Nebius runs only).

## Personalize it (the durable part)

`personalization/child_profile.json` — set your child's name/age:

```json
{ "child":  { "name": "Mia", "age": 7, "voice_ref": null },
  "child2": { "name": "Leo", "age": 9, "voice_ref": null } }
```

The pipeline renames Vivian→Mia / Nathaniel→Leo in **all** scene text
(comic captions and audiobook) before any stage runs. New stories drop in
as `stories/<slug>/story.json` (cast with slots + `nebius_voice`, scenes
with speaker-tagged lines, panels as `panel_NN.png`) — no code changes.

`voice_ref` (a 3-second wav of the child's real voice) is stored per child
for cloning backends. **Current status:** the Pocket's VibeVoice build
silently ignores `reference_audios` (verified 2026-11-30 — data-URL and
uploaded-file refs both produce byte-identical default-voice output), so
cloning is not yet live; the field is wired through for when a cloning
backend is available.

## Voice model (local VibeVoice) — verified findings

- `POST /v1/audio/speech` on the Pocket accepts `{model, input, speed}`.
- Multi-speaker text: `<|speaker 1|>...<|speaker 2|>...`, **max 4 speakers
  per call**.
- Each speaker **slot** has a stable default voice, so fixed slot
  assignment keeps a character's voice consistent across the whole book:
  slot 1 = narrator, slot 2 = Vivian, slot 3 = Nathaniel,
  slot 4 = the scene's guest character.
- `reference_audios` is accepted (HTTP 200) but **ignored** — no cloning.
- Known limitation: guest characters in separate scenes (Grandmother in
  scenes 2 & 25) get different slot-4 voices per call. The three main
  voices are book-consistent. Nebius TTS (named voices) removes the limit.

## Layout (9 pages)

| Page | Panels | Layout |
|---|---|---|
| 1 | 1,2,3 | wide top / two small |
| 2 | 4,5,6 | wide top / two small |
| 3 | 7,8,9,10 | wide / two mid / wide |
| 4 | 11,12,13,14 | wide / two mid / wide |
| 5 | 15,16 | two large side-by-side |
| 6 | 17 | **full-page splash** (The Night Road) |
| 7 | 18,19,20,21 | wide / two mid / wide |
| 8 | 22,23,24 | wide top / two small |
| 9 | 25 | **full-page splash** (Home) |

Dynamic (frame-breaking) panels: 3, 5, 7, 12, 15, 20, 22 — their images
overflow the panel border in the layout.

## First run (2026-11-30, local backend, $0)

- `out/three-lanterns/audiobook.mp3` — 13.9 min, 128 kbps, 25 scenes,
  4-slot VibeVoice cast (RMS-verified, no silent scenes).
- `out/three-lanterns/comic.pdf` — 9 pages, 8.5×11 in, 44.5 MB, all 25
  panels on their correct pages (pypdf text-verified + visual spot-checks).
  Stirling-PDF was down (503, no pod in cluster) so the CDP fallback
  (`agent-browser` CLI: `open file://…` + `pdf`) produced it.
- Layout: full-width caption band at the top of each panel (scene title +
  narration), speech bubble bottom-right (speaker name + first line).
  Clipping caps (200/120 chars) sized to this book's line lengths — no
  ellipsis in the shipped HTML.

## Panel provenance

All 25 panels were generated locally on the 5090 ComfyUI (FLUX.1-schnell,
1024×1024) across two batches: p01–p20 on 2026-11-17
(`/opt/data/reports/20261117/comfy-tl-pNN-*`), p18/19/21–25 re-run on
2026-11-30 (`/opt/data/reports/20261130/comfy-tl2-pNN-*`). Copies live in
`stories/three-lanterns/panels/panel_NN.png`.
