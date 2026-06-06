from datetime import datetime, timedelta, timezone

from api_credit_budgeter.alerter import classify, should_alert, format_alert
from api_credit_budgeter.config import ProviderConfig
from api_credit_budgeter.projection import Projection
from api_credit_budgeter.store import Store


def _proj(pct: float, overshoot: bool = False) -> Projection:
    limit = 1000.0
    used = pct / 100.0 * limit
    return Projection(
        provider="elevenlabs",
        current_used=used,
        limit=limit,
        pct_burned=pct,
        daily_rate=10.0,
        projected_total=(limit * 1.2 if overshoot else used + 50),
        period_end=datetime(2026, 6, 30, tzinfo=timezone.utc),
        days_until_cap=10.0,
        pace_vs_budget=0.0,
    )


def test_classify_threshold():
    assert classify(_proj(85), threshold_pct=80.0) == "threshold"


def test_classify_overshoot():
    assert classify(_proj(40, overshoot=True), threshold_pct=80.0) == "overshoot"


def test_classify_safe():
    assert classify(_proj(40, overshoot=False), threshold_pct=80.0) is None


def test_rate_limit(tmp_path):
    db = tmp_path / "alerts.db"
    with Store(db) as s:
        assert should_alert(s, "elevenlabs", "threshold", cooldown_hours=12) is True
        s.record_alert("elevenlabs", "threshold")
        # immediately after — blocked
        assert should_alert(s, "elevenlabs", "threshold", cooldown_hours=12) is False
        # but a different kind passes
        assert should_alert(s, "elevenlabs", "overshoot", cooldown_hours=12) is True
        # cooldown of 0 passes
        assert should_alert(s, "elevenlabs", "threshold", cooldown_hours=0) is True


def test_format_alert_contains_key_fields():
    pc = ProviderConfig(name="elevenlabs", alert_threshold_pct=80.0)
    msg = format_alert(_proj(90), pc, "threshold")
    assert "elevenlabs" in msg
    assert "%" in msg
    assert "period end" in msg
