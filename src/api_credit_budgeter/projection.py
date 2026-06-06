from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(slots=True)
class Projection:
    provider: str
    current_used: float
    limit: float
    pct_burned: float
    daily_rate: float
    projected_total: float
    period_end: datetime
    days_until_cap: float | None
    pace_vs_budget: float

    def will_overshoot(self) -> bool:
        return self.limit > 0 and self.projected_total > self.limit


def _linreg(xs: list[float], ys: list[float]) -> tuple[float, float]:
    """Plain OLS — returns (slope, intercept)."""
    n = len(xs)
    if n < 2:
        return 0.0, ys[0] if ys else 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0, my
    slope = num / den
    intercept = my - slope * mx
    return slope, intercept


def project(
    *,
    provider: str,
    series: list[tuple[datetime, float]],
    limit: float,
    period_start: datetime,
    period_end: datetime,
    now: datetime | None = None,
) -> Projection:
    """Project end-of-period usage from a list of (captured_at, used) points.

    Uses linear regression on day-offset within the period.
    `series` must have at least one point — typically the snapshots taken
    during the current period.
    """
    if not series:
        raise ValueError("projection requires at least one snapshot")
    now = now or datetime.now(timezone.utc)
    period_days = max(1.0, (period_end - period_start).total_seconds() / 86400.0)
    elapsed_days = max(
        0.0, (now - period_start).total_seconds() / 86400.0
    )

    xs = [(t - period_start).total_seconds() / 86400.0 for t, _ in series]
    ys = [float(u) for _, u in series]
    current_used = ys[-1]

    if len(series) >= 2:
        slope, intercept = _linreg(xs, ys)
        projected_total = max(current_used, slope * period_days + intercept)
        daily_rate = max(0.0, slope)
    else:
        daily_rate = current_used / elapsed_days if elapsed_days > 0 else current_used
        projected_total = daily_rate * period_days

    pct_burned = (current_used / limit * 100.0) if limit > 0 else 0.0

    days_until_cap: float | None = None
    if limit > 0 and daily_rate > 0:
        remaining = limit - current_used
        if remaining > 0:
            days_until_cap = remaining / daily_rate

    expected_at_now = (limit / period_days) * elapsed_days if limit > 0 else 0.0
    pace_vs_budget = (current_used - expected_at_now) if expected_at_now else 0.0

    return Projection(
        provider=provider,
        current_used=current_used,
        limit=limit,
        pct_burned=pct_burned,
        daily_rate=daily_rate,
        projected_total=projected_total,
        period_end=period_end,
        days_until_cap=days_until_cap,
        pace_vs_budget=pace_vs_budget,
    )
