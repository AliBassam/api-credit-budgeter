from __future__ import annotations

from datetime import datetime, timezone
from calendar import monthrange

import httpx

from ..models import UsageSnapshot
from .base import ProviderAdapter, ProviderError


def _month_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or datetime.now(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    last_day = monthrange(now.year, now.month)[1]
    end = start.replace(day=last_day, hour=23, minute=59, second=59)
    return start, end


class AnthropicAdapter(ProviderAdapter):
    """Anthropic usage adapter.

    Two modes, controlled by `mode` option (default `admin`):

    - `admin` — calls the Admin API usage report endpoint
      `GET https://api.anthropic.com/v1/organizations/usage_report/messages`.
      Requires an **Admin API key** (org-level), not a regular `sk-ant-` key.
      Header: `x-api-key: <admin-key>`, `anthropic-version: 2023-06-01`.
      Docs: https://docs.anthropic.com/en/api/admin-api/usage-cost/get-messages-usage-report

    - `manual` — no network call; reads `manual_used` and `manual_limit` from
      options. Use this if you don't have an Admin API key — set the cap
      yourself in config and rely on snapshots from your billing dashboard.
    """

    name = "anthropic"
    units = "tokens"

    async def fetch(self, client: httpx.AsyncClient) -> UsageSnapshot:
        mode = self.options.get("mode", "admin")
        if mode == "manual":
            return self._manual()
        if not self.api_key:
            raise ProviderError("anthropic: missing admin api key (set mode=manual to skip)")

        period_start, period_end = _month_bounds()
        params = {
            "starting_at": period_start.isoformat().replace("+00:00", "Z"),
            "ending_at": period_end.isoformat().replace("+00:00", "Z"),
        }
        r = await client.get(
            "https://api.anthropic.com/v1/organizations/usage_report/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
            params=params,
            timeout=30,
        )
        if r.status_code != 200:
            raise ProviderError(f"anthropic: HTTP {r.status_code}: {r.text[:200]}")
        data = r.json()
        used_tokens = 0
        for bucket in data.get("data", []):
            for result in bucket.get("results", []):
                used_tokens += int(result.get("input_tokens", 0))
                used_tokens += int(result.get("output_tokens", 0))
                used_tokens += int(result.get("cache_creation_input_tokens", 0))
                used_tokens += int(result.get("cache_read_input_tokens", 0))
        limit = float(self.options.get("monthly_cap_tokens", 0))
        return UsageSnapshot(
            provider=self.name,
            used=float(used_tokens),
            limit=limit,
            period_start=period_start,
            period_end=period_end,
            units=self.units,
            raw=data,
        )

    def _manual(self) -> UsageSnapshot:
        period_start, period_end = _month_bounds()
        return UsageSnapshot(
            provider=self.name,
            used=float(self.options.get("manual_used", 0)),
            limit=float(self.options.get("manual_limit", 0)),
            period_start=period_start,
            period_end=period_end,
            units=self.options.get("units", "usd"),
            raw={"mode": "manual"},
        )
