"""Mix per-scene TTS wavs into one bedtime audiobook (mp3 + wav master).

Bedtime pacing:
  - scenes concatenated in story order
  - scene_gap_s of silence between scenes (breathing room)
  - fade_in_s at the start, fade_out_s at the end (gentle to sleep)
  - 44.1 kHz mono, 128 kbps mp3 (small file, phone-friendly)

Local backend: one wav per scene (scene_XX.wav).
Nebius backend: per-line parts (scene_XX_00.wav, _01, ...) + scene_XX.done —
the mixer concatenates the parts in order and treats them as the scene.
"""
from __future__ import annotations

import subprocess
from pathlib import Path


def _dur(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(p)],
                         capture_output=True, text=True)
    return float(out.stdout.strip())


def _scene_files(scene_dir: Path, idx: int) -> list[Path]:
    """Local: scene_XX.wav. Nebius: scene_XX_NN.wav parts (in order)."""
    main = scene_dir / f"scene_{idx:02d}.wav"
    if main.exists():
        return [main]
    parts = sorted(scene_dir.glob(f"scene_{idx:02d}_*.wav"))
    if not parts:
        raise FileNotFoundError(f"no audio for scene {idx} in {scene_dir}")
    return parts


def mix(scene_dir: Path, out_dir: Path, n_scenes: int,
        scene_gap_s: float = 1.5, fade_in_s: float = 0.8, fade_out_s: float = 2.0,
        sample_rate: int = 44100) -> tuple[Path, Path]:
    scene_dir, out_dir = Path(scene_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    master = out_dir / "audiobook_master.wav"

    # Phase 1: collect inputs + per-scene label lists + durations
    inputs: list[str] = []
    scene_labels: list[list[str]] = []   # labels of audio segments per scene
    scene_dur: list[float] = []
    for idx in range(1, n_scenes + 1):
        files = _scene_files(scene_dir, idx)
        labels, dur = [], 0.0
        for f in files:
            k = len(inputs) // 2          # index of the input we are about to add
            inputs += ["-i", str(f)]
            labels.append(f"a{k}")
            dur += _dur(f)
        scene_labels.append(labels)
        scene_dur.append(dur)

    total = sum(scene_dur) + scene_gap_s * (n_scenes - 1)

    # Phase 2: build the filter graph
    filt = ""
    chain: list[str] = []
    for idx in range(n_scenes):
        for lab in scene_labels[idx]:
            filt += f"[{lab}]aresample={sample_rate},aformat=channel_layouts=mono[{lab}r];"
            chain.append(f"{lab}r")
        if idx != n_scenes - 1:
            filt += f"anullsrc=r={sample_rate}:cl=mono:d={scene_gap_s:.3f}[g{idx}];"
            chain.append(f"g{idx}")
    filt += "".join(f"[{c}]" for c in chain)
    filt += (f"concat=n={len(chain)}:v=0:a=1,"
             f"afade=t=in:d={fade_in_s},"
             f"afade=t=out:st={max(total - fade_out_s, 0):.3f}:d={fade_out_s}[out]")

    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", filt,
           "-map", "[out]", "-ar", str(sample_rate), str(master)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg mix failed:\n{r.stderr[-2000:]}")

    mp3 = out_dir / "audiobook.mp3"
    subprocess.run(["ffmpeg", "-y", "-i", str(master), "-codec:a", "libmp3lame",
                    "-b:a", "128k", str(mp3)], check=True, capture_output=True)
    return mp3, master
