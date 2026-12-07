"""Nebius TTS backend — Token Factory gpt-4o-mini-tts with named voices.

Why use this instead of the local VibeVoice?
  - 15+ distinct NAMED voices (alloy, echo, fable, onyx, nova, shimmer,
    coral, verse, ballad, ash, sage, amber, blue, cedar, emerald, rust) —
    every character in the cast gets a permanent, book-consistent voice,
    no 4-slot limit. This is the "true full cast" path.
  - Cost: ~$15 per 1M characters. The Three Lanterns script is ~13k
    characters => ~$0.20 per book. Trivial against the $25 class budget.

Requires NEBIUS_API_KEY (never committed). All spend goes through
budget.BudgetGuard, which hard-stops at the configured limit.
"""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from budget import BudgetGuard

DEFAULT_BASE = "https://api.tokenfactory.nebius.com/v1"
DEFAULT_MODEL = "gpt-4o-mini-tts"
PRICE_PER_1M_CHARS = 15.0  # USD, gpt-4o-mini-tts list price


class NebiusTTS:
    def __init__(self, api_key: str | None = None, base_url: str = DEFAULT_BASE,
                 model: str = DEFAULT_MODEL, budget: "BudgetGuard | None" = None):
        self.api_key = api_key or os.environ.get("NEBIUS_API_KEY", "")
        if not self.api_key:
            raise RuntimeError("NEBIUS_API_KEY is not set (env var or config)")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.budget = budget

    def _post(self, path: str, payload: dict) -> bytes:
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.read()

    def estimate_cost(self, text: str) -> float:
        return len(text) * PRICE_PER_1M_CHARS / 1_000_000

    def generate_scene(self, lines: list[dict], cast: dict, out_path: Path) -> float:
        """Generate one scene. Nebius TTS takes a single voice per call, so we
        generate per LINE (each line = one voice) and return the sum of
        durations; the mixer concatenates them in order."""
        import wave
        total = 0.0
        for i, line in enumerate(lines):
            voice = cast[line["speaker"]].get("nebius_voice", "sage")
            cost = self.estimate_cost(line["text"])
            if self.budget:
                self.budget.check_and_record(f"tts/{line['speaker']}", cost)
            data = self._post("/audio/speech", {
                "model": self.model,
                "voice": voice,
                "input": line["text"],
                "response_format": "wav",
            })
            part = out_path.with_name(f"{out_path.stem}_{i:02d}.wav")
            part.write_bytes(data)
            with wave.open(str(part)) as w:
                total += w.getnframes() / w.getframerate()
        # Mark the scene done (mixer reads the _NN parts if the main file is absent)
        out_path.with_name(out_path.stem + ".done").write_text(str(total))
        return total
