#!/usr/bin/env python3
"""Pipeline orchestrator — kids comic + audiobook (The Three Lanterns).

Stages (each idempotent — existing outputs are skipped):
  tts     generate per-scene audio (local Pocket VibeVoice, or Nebius TTS)
  mix     mix scenes into audiobook.mp3 + wav master
  comic   build comic.html and convert to comic.pdf (Stirling-PDF)
  all     tts -> mix -> comic

Usage:
  python3 run_pipeline.py all            # full run (local backend)
  python3 run_pipeline.py tts mix comic
  python3 run_pipeline.py comic          # just the book (audio already done)

Personalization:
  personalization/child_profile.json renames the child characters in the
  story text (e.g. Vivian -> your child's name) before any stage runs.
  Set voice_ref to a 3-second wav of the child's voice for backends that
  support cloning (future; the Pocket VibeVoice build ignores references).

Cost:
  local backend = $0. Nebius backend = billed through budget.BudgetGuard
  (hard stop at config budget.limit_usd, default $25 class limit).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import yaml  # noqa: E402
except ImportError:  # minimal fallback for the flat config we use
    class _MiniYaml:
        @staticmethod
        def safe_load(text: str) -> dict:
            root: dict = {}
            stack = [(-1, root)]
            for raw in text.splitlines():
                line = raw.split("#", 1)[0].rstrip()
                if not line.strip():
                    continue
                indent = len(line) - len(line.lstrip())
                key, _, val = line.strip().partition(":")
                val = val.strip().strip('"').strip("'")
                while stack and indent <= stack[-1][0]:
                    stack.pop()
                parent = stack[-1][1]
                if val == "":
                    child: dict = {}
                    parent[key] = child
                    stack.append((indent, child))
                else:
                    if val in ("true", "false"):
                        val = val == "true"
                    else:
                        try:
                            val = int(val)
                        except ValueError:
                            try:
                                val = float(val)
                            except ValueError:
                                pass
                    parent[key] = val
            return root
    yaml = _MiniYaml()
from budget import BudgetGuard, BudgetExceeded  # noqa: E402
from mix_audio import mix  # noqa: E402
from tts_local import LocalTTS  # noqa: E402
from assemble_comic import build_html  # noqa: E402


def load_config() -> dict:
    return yaml.safe_load((ROOT / "config.yaml").read_text())


def apply_personalization(story: dict, profile: dict) -> dict:
    """Rename child characters in all scene text per the child profile."""
    renames = {}
    for key, target in (("child", "vivian"), ("child2", "nathaniel")):
        if key in profile and profile[key].get("name"):
            new = profile[key]["name"]
            canon = "Vivian" if target == "vivian" else "Nathaniel"
            short = "Viv" if target == "vivian" else "Nat"
            if new.lower() != canon.lower():
                renames[canon] = new
                renames[short] = new[:3] if len(new) >= 3 else new
    if not renames:
        return story
    for scene in story["scenes"]:
        for line in scene["lines"]:
            t = line["text"]
            for old, new in renames.items():
                t = t.replace(old, new)
            line["text"] = t
    return story


def stage_tts(cfg: dict, story: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    backend = cfg.get("tts_backend", "local")
    done = 0
    for i, scene in enumerate(story["scenes"], 1):
        target = out_dir / f"scene_{i:02d}.wav"
        if target.exists() or (out_dir / f"scene_{i:02d}.done").exists():
            done += 1
            continue
        if backend == "local":
            import os
            lc = cfg["local"]
            tts = LocalTTS(lc["base_url"], os.environ[lc["api_key_env"]],
                           lc.get("model", "microsoft/VibeVoice-1.5B"),
                           lc.get("speed", 0.9))
            dur = tts.generate_scene(scene["lines"], story["cast"], target)
            print(f"  scene {i:02d} ({scene['title']}): {dur:.1f}s")
        else:
            from tts_nebius import NebiusTTS
            b = cfg["budget"]
            guard = BudgetGuard(out_dir.parent / "budget_ledger.json",
                                b.get("limit_usd", 25.0), b.get("warn_pct", 80))
            nc = cfg["nebius"]
            tts = NebiusTTS(base_url=nc.get("base_url"),
                            model=nc.get("tts_model", "gpt-4o-mini-tts"),
                            budget=guard)
            dur = tts.generate_scene(scene["lines"], story["cast"], target)
            print(f"  scene {i:02d} ({scene['title']}): {dur:.1f}s "
                  f"[{guard.report()}]")
    print(f"[tts] {done}/{len(story['scenes'])} scenes already done")


def stage_mix(cfg: dict, story: dict, out_dir: Path) -> None:
    a = cfg.get("audio", {})
    if (out_dir / "audiobook.mp3").exists():
        print("[mix] audiobook.mp3 exists — skipping")
        return
    mp3, master = mix(out_dir, out_dir, len(story["scenes"]),
                      scene_gap_s=a.get("scene_gap_s", 1.5),
                      fade_in_s=a.get("fade_in_s", 0.8),
                      fade_out_s=a.get("fade_out_s", 2.0),
                      sample_rate=a.get("sample_rate", 44100))
    print(f"[mix] {mp3} ({mp3.stat().st_size/1e6:.2f} MB) + {master.name}")


def _pdf_via_cdp(html_path: Path, pdf_path: Path, panels_dir: Path) -> None:
    """Fallback HTML->PDF: headless Chromium via the agent-browser CLI (CDP).

    Stages the HTML + panel PNGs in one temp dir so relative src= resolves,
    opens the file:// URL and prints to PDF. Works with no network services.
    """
    import shutil
    import subprocess
    import tempfile

    cli = shutil.which("agent-browser") or \
        "/opt/data/tools/agent-browser-0.26.0-linux-x64/bin/agent-browser-linux-x64"
    if not Path(cli).exists():
        raise RuntimeError(f"agent-browser CLI not found at {cli}")
    session = "comicpdf"
    with tempfile.TemporaryDirectory(prefix="comic_cdp_") as td:
        tdp = Path(td)
        (tdp / "comic.html").write_bytes(html_path.read_bytes())
        for p in sorted(panels_dir.glob("panel_*.png")):
            (tdp / p.name).symlink_to(p)
        subprocess.run([cli, "open", (tdp / "comic.html").as_uri(),
                        "--session", session], check=True, timeout=120,
                       capture_output=True)
        subprocess.run([cli, "pdf", str(pdf_path), "--session", session],
                       check=True, timeout=300, capture_output=True)


def stage_comic(cfg: dict, story: dict, out_dir: Path) -> None:
    story_dir = ROOT / "stories" / "three-lanterns"
    panels = story_dir / "panels"
    html_path = out_dir / "comic.html"
    pdf_path = out_dir / "comic.pdf"
    if pdf_path.exists():
        print("[comic] comic.pdf exists — skipping")
        return
    build_html(story, panels, html_path)
    try:
        _pdf_via_stirling(cfg, html_path, panels, out_dir, pdf_path)
    except Exception as e:
        print(f"[comic] Stirling failed ({e}); falling back to CDP (agent-browser)")
        _pdf_via_cdp(html_path, pdf_path, panels)
    if not pdf_path.read_bytes()[:4] == b"%PDF":
        raise RuntimeError("converter produced a non-PDF file")
    print(f"[comic] {pdf_path} ({pdf_path.stat().st_size/1e6:.2f} MB)")


def _pdf_via_stirling(cfg: dict, html_path: Path, panels_dir: Path,
                      out_dir: Path, pdf_path: Path) -> None:
    import urllib.request
    import zipfile
    zpath = out_dir / "comic_bundle.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(html_path, "comic.html")
        for p in sorted(panels_dir.glob("panel_*.png")):
            z.write(p, p.name)
    base = cfg["stirling"]["base_url"].rstrip("/")
    auth = json.loads(Path(cfg["stirling"]["auth_file"]).read_text())
    req = urllib.request.Request(base + "/api/v1/auth/login",
                                 data=json.dumps(auth).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        jwt = json.load(r)["session"]["access_token"]
    boundary = "----HermesPdf"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"fileInput\"; "
            f"filename=\"comic_bundle.zip\"\r\nContent-Type: application/zip\r\n\r\n").encode()
    body += zpath.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(base + "/api/v1/convert/html/pdf", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {jwt}",
                                          "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=300) as r:
        pdf = r.read()
    if not pdf.startswith(b"%PDF"):
        raise RuntimeError(f"Stirling returned non-PDF ({len(pdf)} bytes): {pdf[:120]!r}")
    pdf_path.write_bytes(pdf)


def main() -> None:
    stages = sys.argv[1:] or ["all"]
    if "all" in stages:
        stages = ["tts", "mix", "comic"]
    cfg = load_config()
    story_dir = ROOT / "stories" / "three-lanterns"
    story = json.loads((story_dir / "story.json").read_text())
    profile_path = ROOT / "personalization" / "child_profile.json"
    if profile_path.exists():
        story = apply_personalization(story, json.loads(profile_path.read_text()))
        print(f"[personalization] applied {profile_path.name}")
    out_dir = ROOT / "out" / "three-lanterns"

    for st in stages:
        print(f"=== stage: {st} ===")
        try:
            if st == "tts":
                stage_tts(cfg, story, out_dir)
            elif st == "mix":
                stage_mix(cfg, story, out_dir)
            elif st == "comic":
                stage_comic(cfg, story, out_dir)
            else:
                sys.exit(f"unknown stage {st!r} (use: tts mix comic all)")
        except BudgetExceeded as e:
            sys.exit(f"STOPPED (budget): {e}")
    print("done.")


if __name__ == "__main__":
    main()
