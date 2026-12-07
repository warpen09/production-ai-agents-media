"""Nebius image backend — Token Factory gpt-image-1 (cost-aware).

Use cases (local ComfyUI/FLUX is the default image path — this is the
upgrade option when local art isn't good enough):
  - regenerate a single weak panel at high quality
  - hero/splash panels (pages 6 and 9) at 1536px
  - a whole book for a class of kids when the 5090 is busy

Cost model (gpt-image-1 list prices, USD per image):
  1024x1024 low    $0.042
  1024x1024 medium $0.167
  1536x1024 medium $0.256
A full 25-panel book at 1024 medium = ~$4.18. Ten kids' books = ~$42 —
over the $25 class limit, so the budget guard forces a mix: local for the
bulk, Nebius only for hero panels or a few kids' books.
All spend goes through budget.BudgetGuard.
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
DEFAULT_MODEL = "gpt-image-1"
PRICES = {  # USD per image
    ("1024x1024", "low"): 0.042,
    ("1024x1024", "medium"): 0.167,
    ("1536x1024", "medium"): 0.256,
}


class NebiusImages:
    def __init__(self, api_key: str | None = None, base_url: str = DEFAULT_BASE,
                 model: str = DEFAULT_MODEL, budget: "BudgetGuard | None" = None):
        self.api_key = api_key or os.environ.get("NEBIUS_API_KEY", "")
        if not self.api_key:
            raise RuntimeError("NEBIUS_API_KEY is not set")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.budget = budget

    def estimate_cost(self, size: str = "1024x1024", quality: str = "medium") -> float:
        return PRICES.get((size, quality), 0.167)

    def generate(self, prompt: str, out_path: Path,
                 size: str = "1024x1024", quality: str = "medium") -> Path:
        cost = self.estimate_cost(size, quality)
        if self.budget:
            self.budget.check_and_record(f"image/{size}/{quality}", cost)
        payload = {"model": self.model, "prompt": prompt,
                   "size": size, "quality": quality, "n": 1}
        req = urllib.request.Request(f"{self.base_url}/images/generations",
                                     data=json.dumps(payload).encode(),
                                     headers={"Authorization": f"Bearer {self.api_key}",
                                              "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            data = json.load(r)
        b64 = data["data"][0]["b64_json"]
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(__import__("base64").b64decode(b64))
        return out_path
