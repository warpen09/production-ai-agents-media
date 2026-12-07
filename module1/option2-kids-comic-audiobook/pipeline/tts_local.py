"""Local TTS backend — Tiiny Pocket VibeVoice-1.5B (multi-speaker, zero cost).

Voice model (verified against the live Pocket, 2026-11-30):
  - /v1/audio/speech accepts {model, input, speed}; `reference_audios` is
    silently IGNORED by the Pocket build, so there is no voice cloning here.
  - Multi-speaker text MUST use the plain "Speaker N: text" script format
    (lines joined with newlines). DO NOT use <|speaker N|> tags: the model
    VOCALIZES them ("Speaker One: ...") at every tag position.
  - Each speaker SLOT has a stable default voice (slot 1 != slot 2 != ...),
    so assigning each character a fixed slot keeps their voice consistent
    across the whole book.
  - Max 4 speakers per call.

Slot plan (see story.json cast):
  slot 1 = narrator (always)
  slot 2 = vivian   (always)
  slot 3 = nathaniel (always)
  slot 4 = guest    (the scene's adult/other character)

Known limitation: guest characters appearing in separate scenes (e.g.
Grandmother in scenes 2 and 25) get different slot-4 voices per call.
The three main voices (narrator + the two children) are book-consistent.
The Nebius backend (tts_nebius.py) lifts this limit with named voices.
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

MAX_SPEAKERS = 4


class LocalTTS:
    def __init__(self, base_url: str, api_key: str,
                 model: str = "microsoft/VibeVoice-1.5B", speed: float = 0.9):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.speed = speed

    @staticmethod
    def build_input(lines: list[dict], cast: dict) -> tuple[str, list[str]]:
        """Return (vibevoice_input, speakers_used). Enforces the 4-slot cap."""
        parts, used = [], []
        for line in lines:
            slot = cast[line["speaker"]]["slot"]
            if not 1 <= slot <= MAX_SPEAKERS:
                raise ValueError(f"speaker {line['speaker']} has invalid slot {slot}")
            if line["speaker"] not in used:
                used.append(line["speaker"])
            if len(used) > MAX_SPEAKERS:
                raise ValueError(
                    f"scene uses {len(used)} speakers ({used}); VibeVoice supports "
                    f"at most {MAX_SPEAKERS} per call — split the scene")
            parts.append(f"Speaker {slot}: {line['text']}")
        return "\n".join(parts), used

    def generate_scene(self, lines: list[dict], cast: dict, out_path: Path) -> float:
        """Generate one scene's audio. Returns duration in seconds."""
        text, used = self.build_input(lines, cast)
        payload = {"model": self.model, "input": text, "speed": self.speed}
        req = urllib.request.Request(
            f"{self.base_url}/v1/audio/speech",
            data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            if r.status != 200:
                raise RuntimeError(f"TTS HTTP {r.status}: {r.read()[:200]!r}")
            data = r.read()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(data)
        import wave
        with wave.open(str(out_path)) as w:
            return w.getnframes() / w.getframerate()
