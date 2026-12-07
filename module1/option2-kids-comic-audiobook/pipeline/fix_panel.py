#!/usr/bin/env python3
"""Panel consistency fix tool — regenerate, QC, and install comic panels.

Fixes anatomy/consistency defects (extra limbs, animal features on humans,
floating characters, wrong figure age/role) by regenerating individual panels
with the Pocket's FLUX.2-klein-4B, reference-conditioned on the anchor panel
(panel_01.png), with explicit fix guards appended to the scene prompt.

Prompts live in stories/three-lanterns/prompts.json (latest prompt per panel,
extracted from the original ComfyUI job dirs).

Workflow (staged — panels are only touched by `install`):
  1. regen   generate fixed panels into a staging dir
  2. qc      vision-check the staged panels (defect checklist)
  3. install back up the current panels and copy the staged ones over
  4. rebuild the comic:  python3 pipeline/run_pipeline.py comic
     (delete out/three-lanterns/comic.pdf first — stages are idempotent)

Usage:
  python3 fix_panel.py regen 5 6 --guard "Vivian is human, no fox tail"
  python3 fix_panel.py regen 9 --guard-file guards.json
  python3 fix_panel.py regen 5 6 --dry-run        # print final prompts only
  python3 fix_panel.py qc 5 6
  python3 fix_panel.py install 5 6

Options:
  --out DIR       staging dir (default: out/three-lanterns/panel-fix-YYYYMMDD)
  --guard TEXT    guard appended to every selected panel's prompt
  --guard-file F  JSON {"5": "CRITICAL: ..."} with per-panel guards
  --dry-run       print the final prompts, generate nothing
  --model NAME    vision model for qc (default: router's main model)
"""
from __future__ import annotations

import argparse
import base64
import datetime as _dt
import json
import os
import shutil
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORY_DIR = ROOT / "stories" / "three-lanterns"
PANELS_DIR = STORY_DIR / "panels"
PROMPTS_FILE = STORY_DIR / "prompts.json"
ANCHOR = "panel_01.png"
DEFAULT_OUT = ROOT / "out" / "three-lanterns"

# router used by the qc subcommand (Hermes cluster; no auth needed)
ROUTER = os.environ.get("FIX_PANEL_ROUTER",
                        "https://router.warpen09.olares.com/v1")
QC_MODEL = "Olares/unsloth/Qwen3.8-27B-GGUF:UD-Q4_K_XL"

QC_CHECKLIST = (
    "Answer briefly, numbered: "
    "1) Does the girl have a fox tail or any animal ears? (must be human) "
    "2) Boy's legs and arms count (must be 2/2). "
    "3) How many human people? "
    "4) Anyone floating in the air? "
    "5) Any other visual defect (extra limbs, wrong face, broken scene)?"
)


def load_config() -> dict:
    import yaml
    return yaml.safe_load((ROOT / "config.yaml").read_text())


def pocket_key(cfg: dict) -> str:
    """API key from the env var named in config, falling back to /opt/data/.env
    (shell extraction of that file gets mangled by the secret redactor)."""
    env = cfg["local"].get("api_key_env", "TIINY_API_KEY")
    key = os.environ.get(env)
    if key:
        return key
    dotenv = Path("/opt/data/.env")
    if dotenv.exists():
        for line in dotenv.read_text().splitlines():
            line = line.strip()
            if line.startswith(env + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit(f"{env} not set and not found in {dotenv}")


def load_prompts() -> dict:
    return json.loads(PROMPTS_FILE.read_text())


def staging_dir(args) -> Path:
    out = Path(args.out) if args.out else \
        DEFAULT_OUT / f"panel-fix-{_dt.date.today():%Y%m%d}"
    out.mkdir(parents=True, exist_ok=True)
    return out


def build_prompt(prompts: dict, panel: int, guards: dict) -> str:
    base = prompts["prompts"][str(panel)]
    guard = guards.get(str(panel), "")
    return base + guard


def cmd_regen(args) -> None:
    cfg = load_config()
    prompts = load_prompts()
    guards: dict = {}
    if args.guard_file:
        guards.update(json.loads(Path(args.guard_file).read_text()))
    if args.guard:
        for p in args.panels:
            guards[str(p)] = guards.get(str(p), "") + " " + args.guard
    out = staging_dir(args)

    if args.dry_run:
        for p in args.panels:
            print(f"--- panel {p} ---")
            print(build_prompt(prompts, p, guards))
            print()
        return

    key = pocket_key(cfg)
    endpoint = cfg["local"]["base_url"].rstrip("/") + "/v1/images/generations"
    model = prompts.get("model", "black-forest-labs/FLUX.2-klein-4B")
    ref_b64 = base64.b64encode((PANELS_DIR / ANCHOR).read_bytes()).decode()
    ref_uri = "data:image/png;base64," + ref_b64

    for p in args.panels:
        if str(p) not in prompts["prompts"]:
            raise SystemExit(f"no prompt for panel {p} in {PROMPTS_FILE.name}")
        payload = {
            "model": model,
            "prompt": build_prompt(prompts, p, guards),
            "size": prompts.get("size", "1024x1024"),
            "image": ref_uri,
        }
        req = urllib.request.Request(
            endpoint, data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {key}",
                     "Content-Type": "application/json"})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=600) as r:
            data = json.load(r)
        item = data["data"][0]
        dest = out / f"panel_{p:02d}.png"
        if item.get("b64_json"):
            dest.write_bytes(base64.b64decode(item["b64_json"]))
        elif item.get("url"):
            dest.write_bytes(urllib.request.urlopen(item["url"],
                                                    timeout=120).read())
        else:
            raise RuntimeError(f"no image in response: {list(item.keys())}")
        print(f"panel {p}: {dest} ({dest.stat().st_size} bytes, "
              f"{time.time()-t0:.1f}s)", flush=True)
    print(f"staged in {out} — run: python3 fix_panel.py qc {args.panels}")


def _vision_check(path: Path, question: str, model: str,
                  max_tokens: int = 800) -> str:
    """Router chat completion with an image. enable_thinking MUST be off:
    otherwise the model burns max_tokens on stripped reasoning and returns
    empty content (finish=length) on busy panels. One concurrent request only
    — call sequentially."""
    import io
    from PIL import Image
    try:
        resample = Image.Resampling.LANCZOS
    except AttributeError:  # Pillow < 9.1
        resample = Image.LANCZOS  # pyright: ignore[reportAttributeAccessIssue]
    im = Image.open(path).convert("RGB")
    im.thumbnail((768, 768), resample)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    b64 = base64.b64encode(buf.getvalue()).decode()
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": [
            {"type": "image_url",
             "image_url": {"url": "data:image/jpeg;base64," + b64}},
            {"type": "text", "text": question},
        ]}],
        "max_tokens": max_tokens,
        "temperature": 0.2,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        ROUTER.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        d = json.load(r)
    c = d["choices"][0]
    return c["message"]["content"] or "(EMPTY)"


def cmd_qc(args) -> None:
    out = staging_dir(args)
    for p in args.panels:
        path = out / f"panel_{p:02d}.png"
        if not path.exists():
            raise SystemExit(f"{path} not found (run regen first)")
        print(f"--- panel {p} ---")
        print(_vision_check(path, QC_CHECKLIST, args.model))
        print()


def cmd_install(args) -> None:
    out = staging_dir(args)
    stamp = _dt.date.today().strftime("%Y%m%d")
    backup = PANELS_DIR / f"backup-{stamp}"
    for p in args.panels:
        src = out / f"panel_{p:02d}.png"
        dst = PANELS_DIR / f"panel_{p:02d}.png"
        if not src.exists():
            raise SystemExit(f"{src} not found (run regen first)")
        if dst.exists() and not backup.exists():
            backup.mkdir(parents=True)
            shutil.copy2(dst, backup / dst.name)
            print(f"backed up {dst.name} -> {backup.name}/")
        shutil.copy2(src, dst)
        print(f"installed {src.name} -> {dst}")
    print("rebuild the comic: rm out/three-lanterns/comic.pdf && "
          "python3 pipeline/run_pipeline.py comic")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_common(sp):
        sp.add_argument("panels", type=int, nargs="+",
                        help="panel numbers (1-25; 1 is the anchor)")
        sp.add_argument("--out", help="staging dir")

    sp = sub.add_parser("regen", help="generate fixed panels (staged)")
    add_common(sp)
    sp.add_argument("--guard", help="guard text appended to every panel")
    sp.add_argument("--guard-file",
                    help='JSON {"5": "CRITICAL: ..."} per-panel guards')
    sp.add_argument("--dry-run", action="store_true",
                    help="print final prompts, generate nothing")
    sp.set_defaults(fn=cmd_regen)

    sp = sub.add_parser("qc", help="vision-check the staged panels")
    add_common(sp)
    sp.add_argument("--model", default=QC_MODEL, help="vision model")
    sp.set_defaults(fn=cmd_qc)

    sp = sub.add_parser("install", help="back up + copy staged panels over")
    add_common(sp)
    sp.set_defaults(fn=cmd_install)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
