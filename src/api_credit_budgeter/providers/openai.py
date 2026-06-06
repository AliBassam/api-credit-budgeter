from __future__ import annotations

from datetime import datetime, timezone

import httpx

from ..models import UsageSnapshot
from .base import ProviderAdapter, ProviderError
from .anthropic import _month_bounds


class OpenAIAdapter(ProviderAdapter):
    """OpenAI usage adapter.

    Auth: Bearer `OPENAI_ADMIN_KEY` (an **Admin key** with `api.usage.read`).
    Uses the Usage API: https://platform.openai.com/docs/api-reference/usage

    Endpoint: `GET https://api.openai.com/v1/organization/usage/completions`
    aggregated by day. The legacy `/v1/usage` endpoint and the dashboard
    `/dashboard/billing/usage` endpoints are gated and unstable; this adapter
    intentionally uses the supported Usage API.

    If `mode=manual`, reads `manual_used` and `manual_limit` from options
    instead — same fallback as the anthropic adapter.
    """

    name = "openai"
    units = "tokens"
    endpoint = "https://api.openai.com/v1/organization/usage/completions"

    async def fetch(self, client: httpx.AsyncClient) -> UsageSnapshot:
        mode = self.options.get("mode", "admin")
        if mode == "manual":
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
        if not self.api_key:
            raise ProviderError("openai: missing admin api key (set mode=manual to skip)")

        period_start, period_end = _month_bounds()
        params = {
            "start_time": int(period_start.timestamp()),
            "end_time": int(period_end.timestamp()),
            "bucket_width": "1d",
        }
        r = await client.get(
            self.endpoint,
            headers={"Authorization": f"Bearer {self.api_key}"},
            params=params,
            timeout=30,
        )
        if r.status_code != 200:
            raise ProviderError(f"openai: HTTP {r.status_code}: {r.text[:200]}")
        data = r.json()
        used = 0
        for bucket in data.get("data", []):
            for res in bucket.get("results", []):
                used += int(res.get("input_tokens", 0))
                used += int(res.get("output_tokens", 0))
        limit = float(self.options.get("monthly_cap_tokens", 0))
        return UsageSnapshot(
            provider=self.name,
            used=float(used),
            limit=limit,
            period_start=period_start,
            period_end=period_end,
            units=self.units,
            raw=data,
        )
