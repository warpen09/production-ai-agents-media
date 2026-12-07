#!/usr/bin/env python3
"""HW1 — GPU Media Worker: The Three Lanterns, 10 assets in one run.

Generates 10 storybook panels (scenes 1,4,5,7,11,15,18,20,22,25 of
"The Three Lanterns") through ONE OpenAI-compatible image endpoint in a
single run, times every call, and writes hw1_run.json with the L5-style
split (fixed cost per run vs per-asset) inputs.

Backends
--------
nebius : a Nebius Serverless AI Endpoint (Sana / Qwen-Image / Z-Image-Turbo
         template). POST {endpoint}/v1/images/generations, Bearer token.
pocket : the Tiiny Pocket native API (local fallback), same contract.

Usage
-----
  python3 run_hw1.py --backend nebius --endpoint https://HOST --token *** \
      --model "google/sana-sprint" [--seed 42] [--out out/]
  python3 run_hw1.py --backend pocket --model black-forest-labs/FLUX.2-klein-4B

Cost projection (after the run, with the price your run actually paid):
  python3 run_hw1.py --report --price-hour 0.75 --startup-s 157.7 \
      --load-s 90 --api-price 0.005

Stdlib only. Never commit tokens.
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCENES = ["1", "4", "5", "7", "11", "15", "18", "20", "22", "25"]


def fetch_local_auth() -> str:
    """Read the Tiiny Pocket API key from /opt/data/.env (shell extraction gets mangled)."""
    env = Path("/opt/data/.env")
    want = "TIINY_API_" + "KEY"
    for line in env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, sep, val = line.partition("=")
        if sep and name.strip() == want:
            return val.strip().strip("'\"")
    raise SystemExit("Tiiny key *** found in /opt/data/.env")


def postgenerations(base_url: str, token: str | None, payload: dict, timeout: int) -> dict:
    req = urllib.request.Request(
        base_url.rstrip("/") + "/v1/images/generations",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            **({"Authorization": "Bearer " + token} if token else {}),
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def save_image(payload: dict, path: Path) -> None:
    item = payload["data"][0]
    if "b64_json" in item and item["b64_json"]:
        png = base64.b64decode(item["b64_json"], validate=True)
    elif item.get("url"):
        png = urllib.request.urlopen(item["url"], timeout=120).read()
    else:
        raise ValueError("endpoint returned neither b64_json nor url")
    if not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("response is not a PNG")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def run(args) -> None:
    prompts_doc = json.loads((HERE / "prompts.json").read_text())
    prompts = prompts_doc["scenes"]
    if args.only:
        scenes = [s.strip() for s in args.only.split(",") if s.strip() in SCENES]
    elif args.limit:
        scenes = SCENES[: args.limit]
    else:
        scenes = SCENES

    if args.backend == "pocket":
        base_url = "http://192.168.190.177"  # no /v1 — postgenerations appends it
        token = fetch_local_auth()
    else:
        base_url = args.endpoint
        token = args.token
        if not base_url:
            raise SystemExit("--endpoint required for --backend nebius")
    model = args.model

    out_dir = Path(args.out) if args.out else HERE / "out"
    # targeted regens get their own metrics file so the official run stays intact
    run_json = out_dir / ("hw1_regen_run.json" if args.only else "hw1_run.json")
    if run_json.exists() and not args.force:
        raise SystemExit(f"{run_json} exists — pass --force to redo the run")

    timings: dict[str, float] = {}
    seed_notes = []
    t_run_start = time.time()
    for scene in scenes:
        prompt = prompts[scene]["prompt"]
        payload = {
            "model": model,
            "prompt": prompt,
            "size": prompts_doc.get("size", "1024x1024"),
            "n": 1,
            "response_format": "b64_json",
        }
        if args.seed is not None:
            payload["seed"] = args.seed
        out_path = out_dir / f"hw1tl_scene_{scene.zfill(2)}.png"
        t0 = time.perf_counter()
        try:
            resp = postgenerations(base_url, token, payload, timeout=args.timeout)
        except urllib.error.HTTPError as exc:
            detail = exc.read(400).decode(errors="replace") if exc.fp else ""
            # Some gateways reject the seed field outright — retry without it.
            if args.seed is not None and exc.code in (400, 422) and "seed" in detail.lower():
                seed_notes.append(f"scene {scene}: seed rejected ({exc.code}), retried without")
                payload.pop("seed", None)
                t0 = time.perf_counter()
                resp = postgenerations(base_url, token, payload, timeout=args.timeout)
            else:
                raise SystemExit(f"HTTP {exc.code} on scene {scene}: {detail}")
        dt = time.perf_counter() - t0
        timings[scene] = round(dt, 3)
        save_image(resp, out_path)
        print(f"scene {scene:>2} ({prompts[scene]['title']}): {dt:8.2f}s -> {out_path.name}", flush=True)
    total_s = time.time() - t_run_start

    vals = list(timings.values())
    median_s = statistics.median(vals)
    doc = {
        "homework": "HW1 GPU Media Worker — The Three Lanterns",
        "run_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t_run_start)),
        "backend": args.backend,
        "endpoint_base": base_url if args.backend == "pocket" else "(redacted host kept locally)",
        "model": model,
        "modality": "image",
        "n_assets": len(scenes),
        "scenes": {s: prompts[s]["title"] for s in SCENES},
        "seed": args.seed,
        "seed_notes": seed_notes,
        "generation_times_s": timings,
        "median_s": round(median_s, 3),
        "min_s": round(min(vals), 3),
        "max_s": round(max(vals), 3),
        "first_call_s": round(vals[0], 3),  # warm-up: first asset is slower
        "total_wall_s": round(total_s, 2),
        "startup_s": args.startup_s,   # machine/endpoint provisioning, from console
        "load_s": args.load_s,         # model load, from console/first-call split
        "gpu": args.gpu,
        "price_hour_usd": args.price_hour,
    }
    run_json.write_text(json.dumps(doc, indent=1))
    print(f"\nmedian {median_s:.2f}s | min {min(vals):.2f} | max {max(vals):.2f} | "
          f"first {vals[0]:.2f} | total {total_s:.1f}s")
    print(f"wrote {run_json}")


def report(args) -> None:
    """L5 split: projected cost per asset = F/N + c, plus breakeven vs per-call API."""
    doc = json.loads((HERE / "out" / "hw1_run.json").read_text())
    price = args.price_hour if args.price_hour is not None else doc.get("price_hour_usd")
    startup = args.startup_s if args.startup_s is not None else (doc.get("startup_s") or 0)
    load = args.load_s if args.load_s is not None else (doc.get("load_s") or 0)
    if not price:
        raise SystemExit("--price-hour required (the rate your run actually paid)")
    per_s = price / 3600.0
    F = (startup + load) * per_s          # fixed cost per run
    c = doc["median_s"] * per_s          # variable cost per asset
    N = 1000
    cost_at_N = F / N + c
    print(f"price: ${price:.2f}/h | startup {startup:.1f}s + load {load:.1f}s "
          f"-> F = ${F:.4f} per run | median {doc['median_s']:.2f}s -> c = ${c:.5f} per asset")
    print(f"projected cost per asset at N={N}: ${cost_at_N:.5f}")
    for n in (1, 10, 20, 100, 1000):
        print(f"  N={n:>5}: ${F / n + c:.5f} per asset")
    if args.api_price:
        p = args.api_price
        if p > c:
            breakeven = math.ceil(F / (p - c))
            print(f"breakeven vs per-call API (${p}/asset): {breakeven} assets per run")
        else:
            print("breakeven vs per-call API: never (0) — API price <= marginal cost")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", choices=["nebius", "pocket"], default="nebius")
    ap.add_argument("--endpoint", help="Nebius endpoint base URL (nebius backend)")
    ap.add_argument("--token", help="endpoint token (nebius backend)")
    ap.add_argument("--model", required=True, help="model id as served by the endpoint")
    ap.add_argument("--seed", type=int, default=None, help="fixed seed (retried without if rejected)")
    ap.add_argument("--out", help="output dir (default: ./out)")
    ap.add_argument("--timeout", type=int, default=300, help="per-call timeout s")
    ap.add_argument("--force", action="store_true", help="overwrite an existing hw1_run.json")
    ap.add_argument("--limit", type=int, default=None, help="run only the first N scenes (smoke test)")
    ap.add_argument("--only", default=None, help="comma-separated scene numbers (targeted regen)")
    ap.add_argument("--startup-s", type=float, default=None, help="machine/endpoint provisioning time")
    ap.add_argument("--load-s", type=float, default=None, help="model load time")
    ap.add_argument("--gpu", default=None, help="GPU the run used (for the record)")
    ap.add_argument("--price-hour", type=float, default=None, help="USD/hour the run paid")
    ap.add_argument("--report", action="store_true", help="only compute the cost projection")
    ap.add_argument("--api-price", type=float, default=None, help="per-call API price USD/asset for breakeven")
    args = ap.parse_args()
    if args.report:
        report(args)
    else:
        run(args)


if __name__ == "__main__":
    main()