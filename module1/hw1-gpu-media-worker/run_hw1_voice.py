#!/usr/bin/env python3
"""HW1 voice stage: load VoxCPM2, probe TTS API shape, then 10 greetings."""
import json, time, urllib.request, urllib.parse, os, sys, base64

BASE = os.environ.get("TIINY_BASE", "http://192.168.190.177")
KEY = os.environ["TIINY_API_KEY"]
OUT = "/opt/data/reports/20261127/hw1-gpu-media-worker"
ZIMG = "Tongyi-MAI/Z-Image-Turbo"
VOX = "openbmb/VoxCPM2"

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
    req = urllib.request.Request(BASE + path, headers={"Authorization": f"Bearer {KEY}"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))

def wait_state(mid, want, timeout=600):
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = api_get("/api/v1/models/npu/status")
        for m in d.get("models", []):
            if m.get("model_id") == mid:
                if m.get("status") == want:
                    return
                if m.get("status") in ("stopped", "error"):
                    raise RuntimeError(f"{mid} -> {m.get('status')}")
        time.sleep(3)
    raise TimeoutError(f"{mid} not {want} after {timeout}s")

def raw_post(path, body, timeout=300):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    r = urllib.request.urlopen(req, timeout=timeout)
    return r.headers.get("Content-Type"), r.read()

run = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
if os.path.exists(os.path.join(OUT, "hw1_run.json")):
    prev = json.load(open(os.path.join(OUT, "hw1_run.json")))
    run.update({k: prev[k] for k in prev if k != "finished"})

t = time.time(); api(f"/api/v1/models/{urllib.parse.quote(ZIMG, safe='')}/stop", {})
run["voice_prep_unload_s"] = round(time.time() - t, 2)
print(f"unloaded Z-Image in {run['voice_prep_unload_s']}s", flush=True)

t = time.time(); api(f"/api/v1/models/{urllib.parse.quote(VOX, safe='')}/start", {})
wait_state(VOX, "running")
run["voice_startup_load_s"] = round(time.time() - t, 2)
print(f"VoxCPM2 RUNNING after {run['voice_startup_load_s']}s", flush=True)

# ---- probe the TTS endpoint shape ----
probe_text = GREETINGS[0]
probe = None
for path, body in [
    ("/v1/audio/speech", {"model": VOX, "input": probe_text, "voice": "default"}),
    ("/v1/audio/speech", {"model": VOX, "input": probe_text}),
    ("/v1/chat/completions", {"model": VOX, "messages": [{"role": "user", "content": probe_text}], "modalities": ["audio"]}),
]:
    try:
        ct, data = raw_post(path, body)
        print(f"PROBE OK {path} body_keys={list(body.keys())} content-type={ct} bytes={len(data)}", flush=True)
        print("first bytes:", data[:24], flush=True)
        probe = (path, body, ct, data)
        break
    except Exception as e:
        print(f"PROBE FAIL {path} {list(body.keys())}: {e}", flush=True)

if probe is None:
    print("PROBE FAILED ALL — dumping available routes", flush=True)
    try:
        print(api_get("/v1/models"), flush=True)
    except Exception as e:
        print("models err", e, flush=True)
    sys.exit(1)

path, body_tpl, ct, _ = probe
voices = []
for i, text in enumerate(GREETINGS, 1):
    body = dict(body_tpl); body["input"] = text
    t0 = time.time()
    ct2, audio = raw_post(path, body)
    dt = time.time() - t0
    fmt = "mp3" if "mp3" in (ct2 or "") or audio[:3] == b"ID3" or audio[:2] == b"\xff\xf3" else "wav"
    fn = f"hw1_voice_{i:02d}.{fmt}"
    open(os.path.join(OUT, fn), "wb").write(audio)
    voices.append({"file": fn, "text": text, "time_s": round(dt, 2), "bytes": len(audio), "content_type": ct2})
    print(f"voice {i:02d}: {dt:5.1f}s {len(audio)}B {ct2}", flush=True)
run["voice_assets"] = voices
run["voice_endpoint"] = path

t = time.time()
api(f"/api/v1/models/{urllib.parse.quote(VOX, safe='')}/stop", {})
run["cleanup_s"] = round(time.time() - t, 2)
run["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
json.dump(run, open(os.path.join(OUT, "hw1_run.json"), "w"), indent=2)
print("VOICE STAGE DONE", flush=True)
