# HW1 · The Three Lanterns — 10-panel GPU media run

DataTalksClub **Production AI Agents for Generative Media** — Module 1 homework
(GPU Media Worker). Ten 1024×1024 storybook panels from *The Three Lanterns*
children's fantasy story, generated in **one run** (one model load, ten
generations) with `black-forest-labs/FLUX.2-klein-4B`, seed 42.

## Quick start

```bash
# local lane (Tiiny Pocket NPU, OpenAI-compatible /v1/images/generations)
python3 run_hw1.py --backend pocket --model black-forest-labs/FLUX.2-klein-4B --seed 42

# Nebius serverless endpoint (same contract; needs NEBIUS_API_KEY + endpoint URL)
python3 run_hw1.py --backend nebius --endpoint https://<endpoint>.serverless.nebius.com \
    --model <served-model-id> --seed 42

# targeted regeneration of specific scenes (writes out/hw1_regen_run.json)
python3 run_hw1.py --backend pocket --only 11,15 --force

# cost projection from a finished run
python3 run_hw1.py --report
```

## Results

- **Median 16.80 s/asset** (min 16.57, max 23.44 incl. warm-up; 175.4 s total) → `out/hw1_run.json`
- Projected at N=1000 on a comparable Nebius L40S-preemptible: **≈ $0.0035/asset (~$3.50)**;
  run itself cost $0 cloud (local hardware). Full math in `hw1_answers.md`.

## Layout

| Path | What |
|---|---|
| `hw1_answers.md` | the seven homework answers + disclosure + Learning-in-Public draft |
| `run_hw1.py` | runner: timing, cost report, pocket/nebius backends |
| `prompts.json` | 10 self-contained scene prompts (scenes 1, 4, 5, 7, 11, 15, 18, 20, 22, 25) |
| `out/hw1tl_scene_*.png` | final asset set (8 from the run; scenes 11/15 are the QC-passed comic versions — see answers) |
| `out/hw1_run.json` | official run metrics |
| `out/run1-standalone/` | archived standalone attempts for scenes 11/15 (figure-count drift) |

## Notes

- Scenes 11/15 drift on figure count under standalone prompts across seeds; the final
  assets use the reference-conditioned comic versions (same model/story, QC-passed
  2026-12-03). Documented honestly in `hw1_answers.md`.
- This repo's origin is the self-hosted Gitea (`hungworks/production-ai-agents-media`).