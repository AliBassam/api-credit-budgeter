from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import httpx

from .config import Config, ProviderConfig
from .projection import Projection
from .store import Store


def should_alert(
    store: Store, provider: str, kind: str, cooldown_hours: float, *, now: datetime | None = None
) -> bool:
    last = store.last_alert(provider, kind)
    if last is None:
        return True
    now = now or datetime.now(timezone.utc)
    return (now - last) >= timedelta(hours=cooldown_hours)


def classify(proj: Projection, threshold_pct: float) -> str | None:
    if proj.limit <= 0:
        return None
    if proj.pct_burned >= threshold_pct:
        return "threshold"
    if proj.will_overshoot():
        return "overshoot"
    return None


def format_alert(proj: Projection, pc: ProviderConfig, kind: str) -> str:
    pct = proj.pct_burned
    proj_pct = (proj.projected_total / proj.limit * 100.0) if proj.limit else 0.0
    days = (
        f"{proj.days_until_cap:.1f}" if proj.days_until_cap is not None else "n/a"
    )
    head = "⚠️ THRESHOLD" if kind == "threshold" else "🔥 OVERSHOOT PROJECTED"
    return (
        f"{head}: {pc.name}\n"
        f"used {proj.current_used:,.0f} / {proj.limit:,.0f} ({pct:.1f}%)\n"
        f"projected end-of-period: {proj.projected_total:,.0f} ({proj_pct:.1f}%)\n"
        f"days until cap at current rate: {days}\n"
        f"period end: {proj.period_end.date().isoformat()}"
    )


def send_telegram(token: str, chat_id: str, text: str) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    r = httpx.post(url, json={"chat_id": chat_id, "text": text}, timeout=15)
    return r.status_code == 200


def maybe_alert(
    cfg: Config, store: Store, proj: Projection, pc: ProviderConfig
) -> str | None:
    kind = classify(proj, pc.alert_threshold_pct)
    if kind is None:
        return None
    if not should_alert(store, pc.name, kind, cfg.alert_cooldown_hours):
        return None
    text = format_alert(proj, pc, kind)
    token = os.environ.get(cfg.telegram_bot_token_env)
    chat_id = os.environ.get(cfg.telegram_chat_id_env)
    if token and chat_id:
        send_telegram(token, chat_id, text)
    store.record_alert(pc.name, kind)
    return text
