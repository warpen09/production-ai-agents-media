#!/usr/bin/env python3
"""L2 consistency experiments for HW1 (DataTalksClub Production AI Agents, M1 L2).
Local path: Z-Image-Turbo on Tiiny Pocket via its native OpenAI-compatible API
(seed is accepted natively; the Router contract does not declare it).
"""
import json, base64, hashlib, time, urllib.request, os

BASE = os.environ.get("TIINY_BASE", "http://192.168.190.177")
KEY = os.environ["TIINY_API_KEY"]
OUT = "/opt/data/reports/20261127/hw1-gpu-media-worker"

FOX_SNOW = ("A small red fox with round spectacles and a green scarf, sitting on a snowy "
            "hillside at dusk, two snowy fir trees, wrapped presents nearby, "
            "painterly storybook style, soft lighting")
FOX_BEACH = ("A small red fox with round spectacles and a green scarf, sitting on a sandy "
             "beach at dusk, gentle waves, a wrapped present in the sand, "
             "painterly storybook style, soft lighting")
SNOWMAN_A = ("A cheerful snowman wearing a red hat and red scarf, in a snow-covered village "
             "at dusk, warm glowing windows, painterly storybook style, soft lighting")
SNOWMAN_B = ("A cheerful snowman wearing a red hat and red scarf, on a sandy beach at dusk, "
             "gentle waves, painterly storybook style, soft lighting")

def gen(prompt, out, seed=None):
    body = {"model": "Tongyi-MAI/Z-Image-Turbo", "prompt": prompt, "size": "1024x1024"}
    if seed is not None:
        body["seed"] = seed
    req = urllib.request.Request(BASE + "/v1/images/generations",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    t0 = time.time()
    d = json.load(urllib.request.urlopen(req, timeout=300))
    dt = time.time() - t0
    img = base64.b64decode(d["data"][0]["b64_json"])
    open(os.path.join(OUT, out), "wb").write(img)
    h = hashlib.sha256(img).hexdigest()
    print(f"{out:28s} seed={str(seed):>5s} {dt:5.1f}s {h[:16]}", flush=True)
    return h, dt

results = {"model": "tiiny/Tongyi-MAI/Z-Image-Turbo", "experiments": {}}

# Exp 2: leave out the seed -> two calls, two different images
h, t = gen(FOX_SNOW, "exp2_noseed_a.png"); results["experiments"]["exp2_noseed_a"] = {"hash": h, "t": t}
h, t = gen(FOX_SNOW, "exp2_noseed_b.png"); results["experiments"]["exp2_noseed_b"] = {"hash": h, "t": t}

# Exp 3: the seed is a setting -> seed 7 vs seed 8, same character+scene
h, t = gen(FOX_SNOW, "exp3_seed7.png", 7); results["experiments"]["exp3_seed7"] = {"hash": h, "t": t, "seed": 7}
h, t = gen(FOX_SNOW, "exp3_seed8.png", 8); results["experiments"]["exp3_seed8"] = {"hash": h, "t": t, "seed": 8}

# Exp 4: same character, new scene -> same seed, snow vs beach
h, t = gen(FOX_SNOW, "exp4_seed7_snow.png", 7); results["experiments"]["exp4_seed7_snow"] = {"hash": h, "t": t, "seed": 7}
h, t = gen(FOX_BEACH, "exp4_seed7_beach.png", 7); results["experiments"]["exp4_seed7_beach"] = {"hash": h, "t": t, "seed": 7}

# Practice (share card): snowman, one scene / new seed / new scene
h, t = gen(SNOWMAN_A, "practice_scene_a_seed100.png", 100); results["experiments"]["practice_a_100"] = {"hash": h, "t": t, "seed": 100}
h, t = gen(SNOWMAN_A, "practice_scene_a_seed200.png", 200); results["experiments"]["practice_a_200"] = {"hash": h, "t": t, "seed": 200}
h, t = gen(SNOWMAN_B, "practice_scene_b_seed100.png", 100); results["experiments"]["practice_b_100"] = {"hash": h, "t": t, "seed": 100}

results["prompts"] = {"fox_snow": FOX_SNOW, "fox_beach": FOX_BEACH, "snowman_a": SNOWMAN_A, "snowman_b": SNOWMAN_B}
json.dump(results, open(os.path.join(OUT, "results.json"), "w"), indent=2)
print("DONE")
