from datetime import datetime, timezone, timedelta

from api_credit_budgeter.models import UsageSnapshot
from api_credit_budgeter.store import Store


def _snap(provider="elevenlabs", used=1000.0, captured=None):
    now = captured or datetime.now(timezone.utc)
    return UsageSnapshot(
        provider=provider,
        used=used,
        limit=10000.0,
        period_start=now.replace(day=1),
        period_end=now.replace(day=28),
        captured_at=now,
        raw={"x": 1},
    )


def test_insert_and_dedup_same_day(tmp_path):
    db = tmp_path / "test.db"
    with Store(db) as s:
        snap = _snap()
        assert s.insert_snapshot(snap) is True
        # second insert same provider+day is a duplicate
        assert s.insert_snapshot(snap) is False
        assert len(s.history("elevenlabs")) == 1


def test_history_ordered(tmp_path):
    db = tmp_path / "test.db"
    with Store(db) as s:
        base = datetime(2026, 6, 1, 12, tzinfo=timezone.utc)
        for i in range(3):
            s.insert_snapshot(_snap(used=100 * i, captured=base + timedelta(days=i)))
        rows = s.history("elevenlabs")
        assert len(rows) == 3
        # newest first
        assert rows[0]["used"] >= rows[-1]["used"]


def test_provider_isolation(tmp_path):
    db = tmp_path / "test.db"
    with Store(db) as s:
        s.insert_snapshot(_snap(provider="elevenlabs"))
        s.insert_snapshot(_snap(provider="anthropic"))
        assert set(s.providers()) == {"anthropic", "elevenlabs"}
