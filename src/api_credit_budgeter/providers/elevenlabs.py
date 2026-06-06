from __future__ import annotations

from datetime import datetime, timezone

import httpx

from ..models import UsageSnapshot
from .base import ProviderAdapter, ProviderError


class ElevenLabsAdapter(ProviderAdapter):
    """ElevenLabs subscription/usage adapter.

    Auth: header `xi-api-key: <key>`. Get a key from
    https://elevenlabs.io/app/settings/api-keys
    """

    name = "elevenlabs"
    units = "characters"
    endpoint = "https://api.elevenlabs.io/v1/user/subscription"

    async def fetch(self, client: httpx.AsyncClient) -> UsageSnapshot:
        if not self.api_key:
            raise ProviderError("elevenlabs: missing api key")
        r = await client.get(
            self.endpoint,
            headers={"xi-api-key": self.api_key, "accept": "application/json"},
            timeout=30,
        )
        if r.status_code != 200:
            raise ProviderError(f"elevenlabs: HTTP {r.status_code}: {r.text[:200]}")
        data = r.json()
        used = float(data.get("character_count", 0))
        limit = float(data.get("character_limit", 0))
        reset_ts = data.get("next_character_count_reset_unix")
        period_end = (
            datetime.fromtimestamp(reset_ts, tz=timezone.utc)
            if reset_ts
            else datetime.now(timezone.utc)
        )
        period_start = period_end.replace(day=1)
        return UsageSnapshot(
            provider=self.name,
            used=used,
            limit=limit,
            period_start=period_start,
            period_end=period_end,
            units=self.units,
            raw=data,
        )
