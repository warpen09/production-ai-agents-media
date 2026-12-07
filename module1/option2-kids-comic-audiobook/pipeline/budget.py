"""Cost guard for the $25 class budget (Nebius spend only — local is $0).

Every billed call goes through check_and_record(), which:
  - adds the estimated cost to a persistent ledger (out/budget_ledger.json)
  - raises BudgetExceeded at the hard limit (default $25.00)
  - prints a warning at warn_pct (default 80%)
The ledger survives restarts, so a killed run can't double-spend past the cap.
"""
from __future__ import annotations

import json
from pathlib import Path


class BudgetExceeded(RuntimeError):
    pass


class BudgetGuard:
    def __init__(self, ledger_path: Path, limit_usd: float = 25.0, warn_pct: int = 80):
        self.ledger_path = Path(ledger_path)
        self.limit = float(limit_usd)
        self.warn_at = self.limit * warn_pct / 100.0
        self.ledger = self._load()

    def _load(self) -> dict:
        if self.ledger_path.exists():
            return json.loads(self.ledger_path.read_text())
        return {"limit_usd": self.limit, "spent_usd": 0.0, "entries": []}

    def _save(self) -> None:
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        self.ledger_path.write_text(json.dumps(self.ledger, indent=2))

    @property
    def spent(self) -> float:
        return float(self.ledger["spent_usd"])

    @property
    def remaining(self) -> float:
        return self.limit - self.spent

    def check_and_record(self, label: str, cost_usd: float) -> None:
        """Record a spend BEFORE the call runs (estimate-first = safe)."""
        if self.spent + cost_usd > self.limit:
            raise BudgetExceeded(
                f"budget: {cost_usd:.4f} for {label!r} would push spend to "
                f"{self.spent + cost_usd:.2f} > limit {self.limit:.2f} — aborting "
                f"BEFORE the call")
        self.ledger["spent_usd"] = round(self.spent + cost_usd, 6)
        self.ledger["entries"].append({"label": label, "cost_usd": round(cost_usd, 6),
                                       "running_total": round(self.spent, 6)})
        self._save()
        if self.spent >= self.warn_at:
            print(f"[budget] WARNING: {self.spent:.2f}/{self.limit:.2f} USD spent "
                  f"({100*self.spent/self.limit:.0f}%)")

    def report(self) -> str:
        return (f"budget: {self.spent:.2f}/{self.limit:.2f} USD "
                f"({100*self.spent/self.limit:.1f}%), "
                f"{len(self.ledger['entries'])} billed calls")
