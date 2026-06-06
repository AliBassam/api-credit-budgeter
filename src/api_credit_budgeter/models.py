from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any


@dataclass(slots=True)
class UsageSnapshot:
    provider: str
    used: float
    limit: float
    period_start: datetime
    period_end: datetime
    units: str = "tokens"
    captured_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    raw: dict[str, Any] = field(default_factory=dict)

    def pct(self) -> float:
        if self.limit <= 0:
            return 0.0
        return min(100.0, 100.0 * self.used / self.limit)

    def to_row(self) -> dict[str, Any]:
        d = asdict(self)
        d["captured_at"] = self.captured_at.isoformat()
        d["period_start"] = self.period_start.isoformat()
        d["period_end"] = self.period_end.isoformat()
        return d
