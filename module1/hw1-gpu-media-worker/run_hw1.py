#!/usr/bin/env python3
"""HW1 run: 10 media assets in one run (image lane), then 10 (voice lane).
Local path: Tiiny Pocket. Z-Image-Turbo (images) + VoxCPM2 (TTS).
Measures: unload, startup/model-load, per-asset generation times.
"""
import json, base64, hashlib, time, urllib.request, urllib.parse, os, sys

BASE = os.environ.get("TIINY_BASE", "http://192.168.190.177")
KEY = os.environ["TIINY_API_KEY"]
OUT = "/opt/data/reports/20261127/hw1-gpu-media-worker"
ZIMG = "Tongyi-MAI/Z-Image-Turbo"
VOX = "openbmb/VoxCPM2"

CHAR = "A small red fox with round spectacles and a green scarf"
SCENES = [
    "sitting on a snow-covered hillside at dusk, two snowy fir trees, wrapped presents nearby",
    "in front of a tall decorated Christmas tree with glowing fairy lights and wrapped presents",
    "beside a crackling fireplace with red stockings hanging on the mantel, warm light",
    "in a snowy garden next to a cheerful snowman wearing a red hat",
    "at a candlelit window looking out over a snowy night, frost on the glass",
    "at a Christmas market with glowing stalls, string lights and a snow globe",
    "wrapping a present with a spool of red ribbon and a pair of scissors",
    "by a window on a starry night, a brass telescope on a tripod pointing at the stars",
    "pulling a small sleigh loaded with presents through deep snow",
    "watching New Year fireworks over a snowy village at midnight",
]
GREETINGS = [
    "Happy holidays from your little fox friend. Wishing you a cozy, bright season.",
    "May your Christmas tree be tall, your presents be wrapped, and your heart be full.",
    "Here's to warm fires, hot cocoa, and the people who make winter feel like home.",
    "A little snow, a little sparkle, and a whole lot of love. Happy holidays!",
    "May every candle you light this season shine a little brighter for someone.",
    "Wishing you a holiday market of tiny joys: warm drinks, soft lights, good company.",
    "Hope your presents are wrapped with patience and opened with delight.",
    "Look up tonight. The stars are out, and so are we. Happy holidays.",
    "May your path through the snow be short, and your home be warm when you arrive.",
    "A happy new year, full of new light. From your fox friend, with love.",
]

def api(path, body, timeout=300):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))

def api_get(path, timeout=30):
    req = urllib.request.Request(BASE + path,
        headers={"Authorization": f"Bearer {KEY}"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))

def model_state(mid):
    d = api_get("/api/v1/models/npu/status")
    for m in d.get("models", []):
        if m.get("model_id") == mid or m.get("id") == mid:
            return m.get("status")
    return None

def wait_state(mid, want, timeout=600):
    t0 = time.time()
    while time.time() - t0 < timeout:
        s = model_state(mid)
        if s == want:
            return time.time() - t0
        if s in ("stopped", "error"):
            raise RuntimeError(f"{mid} -> {s}")
        time.sleep(3)
    raise TimeoutError(f"{mid} not {want} after {timeout}s")

run = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
STAGE = os.environ.get("STAGE", "all")

# ---- IMAGE RUN: one startup, one model load, 10 generations ----
if STAGE == "voice":
    prev = json.load(open(os.path.join(OUT, "hw1_run.json")))
    run.update({k: prev[k] for k in prev if k != "finished"})
else:
    t = time.time(); api(f"/api/v1/models/{urllib.parse.quote(ZIMG, safe='')}/stop", {})
    run["image_unload_s"] = round(time.time() - t, 2)
    print(f"unloaded Z-Image in {run['image_unload_s']}s", flush=True)

    t = time.time(); api(f"/api/v1/models/{urllib.parse.quote(ZIMG, safe='')}/start", {})
    t_load = wait_state(ZIMG, "running")
    run["image_startup_load_s"] = round(time.time() - t, 2)
    print(f"Z-Image RUNNING after {run['image_startup_load_s']}s (polled {t_load:.1f}s)", flush=True)

    assets = []
    for i, scene in enumerate(SCENES, 1):
        prompt = f"{CHAR}, {scene}, painterly storybook style, soft lighting"
        t0 = time.time()
        d = api("/v1/images/generations", {"model": ZIMG, "prompt": prompt, "size": "1024x1024", "seed": 7})
        dt = time.time() - t0
        img = base64.b64decode(d["data"][0]["b64_json"])
        fn = f"hw1_card_{i:02d}.png"
        open(os.path.join(OUT, fn), "wb").write(img)
        h = hashlib.sha256(img).hexdigest()
        assets.append({"file": fn, "scene": scene, "seed": 7, "time_s": round(dt, 2), "sha256": h[:16]})
        print(f"card {i:02d}: {dt:5.1f}s {h[:12]}", flush=True)
    run["image_assets"] = assets

if STAGE == "image":
    run["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    json.dump(run, open(os.path.join(OUT, "hw1_run.json"), "w"), indent=2)
    print("IMAGE STAGE DONE (Z-Image left loaded for voice stage)", flush=True)
    sys.exit(0)

# ---- VOICE RUN: load VoxCPM2, 10 TTS generations ----
t = time.time(); api(f"/api/v1/models/{urllib.parse.quote(ZIMG, safe='')}/stop", {})
run["voice_prep_unload_s"] = round(time.time() - t, 2)
t = time.time(); api(f"/api/v1/models/{urllib.parse.quote(VOX, safe='')}/start", {})
wait_state(VOX, "running")
run["voice_startup_load_s"] = round(time.time() - t, 2)
print(f"VoxCPM2 RUNNING after {run['voice_startup_load_s']}s", flush=True)

voices = []
for i, text in enumerate(GREETINGS, 1):
    t0 = time.time()
    try:
        req = urllib.request.Request(BASE + "/v1/audio/speech",
            data=json.dumps({"model": VOX, "input": text, "voice": "default"}).encode(),
            headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
        audio = urllib.request.urlopen(req, timeout=300).read()
        fmt = "mp3"
    except Exception as e:
        # fallback: try wav
        req = urllib.request.Request(BASE + "/v1/audio/speech",
            data=json.dumps({"model": VOX, "input": text}).encode(),
            headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
        audio = urllib.request.urlopen(req, timeout=300).read()
        fmt = "wav"
    dt = time.time() - t0
    fn = f"hw1_voice_{i:02d}.{fmt}"
    open(os.path.join(OUT, fn), "wb").write(audio)
    voices.append({"file": fn, "text": text, "time_s": round(dt, 2), "bytes": len(audio)})
    print(f"voice {i:02d}: {dt:5.1f}s {len(audio)}B", flush=True)
run["voice_assets"] = voices

# ---- cleanup: unload both media models, restore found state (TA pair only) ----
t = time.time(); api(f"/api/v1/models/{urllib.parse.quote(VOX, safe='')}/stop", {})
api(f"/api/v1/models/{urllib.parse.quote(ZIMG, safe='')}/stop", {})
run["cleanup_s"] = round(time.time() - t, 2)
run["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
json.dump(run, open(os.path.join(OUT, "hw1_run.json"), "w"), indent=2)
print("DONE", flush=True)
