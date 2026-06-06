from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime

import httpx

from .config import Config, ProviderConfig
from .models import UsageSnapshot
from .providers import get_adapter
from .projection import Projection, project
from .store import Store


@dataclass
class FetchResult:
    provider: str
    snapshot: UsageSnapshot | None
    error: str | None = None


async def fetch_one(client: httpx.AsyncClient, pc: ProviderConfig) -> FetchResult:
    try:
        cls = get_adapter(pc.name)
        adapter = cls(api_key=pc.api_key(), options=pc.options)
        snap = await adapter.fetch(client)
        if pc.monthly_cap and pc.monthly_cap > 0:
            snap.limit = float(pc.monthly_cap)
        return FetchResult(provider=pc.name, snapshot=snap)
    except Exception as e:  # noqa: BLE001 — surface every adapter failure
        return FetchResult(provider=pc.name, snapshot=None, error=str(e))


async def fetch_all(cfg: Config) -> list[FetchResult]:
    enabled = [p for p in cfg.providers if p.enabled]
    async with httpx.AsyncClient() as client:
        return await asyncio.gather(*(fetch_one(client, p) for p in enabled))


def store_results(store: Store, results: list[FetchResult]) -> list[tuple[str, bool]]:
    out = []
    for r in results:
        if r.snapshot is None:
            continue
        inserted = store.insert_snapshot(r.snapshot)
        out.append((r.provider, inserted))
    return out


def project_provider(store: Store, pc: ProviderConfig) -> Projection | None:
    latest = store.latest(pc.name)
    if not latest:
        return None
    period_start = datetime.fromisoformat(latest["period_start"])
    period_end = datetime.fromisoformat(latest["period_end"])
    rows = store.in_period(pc.name, period_start)
    series = [
        (datetime.fromisoformat(r["captured_at"]), float(r["used"])) for r in rows
    ]
    limit = float(latest["limit"])
    if pc.monthly_cap and pc.monthly_cap > 0:
        limit = float(pc.monthly_cap)
    if not series:
        return None
    return project(
        provider=pc.name,
        series=series,
        limit=limit,
        period_start=period_start,
        period_end=period_end,
    )
