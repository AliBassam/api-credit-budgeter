from datetime import datetime, timedelta, timezone

from api_credit_budgeter.projection import project, _linreg


def test_linreg_perfect_line():
    slope, intercept = _linreg([0, 1, 2, 3], [0, 10, 20, 30])
    assert abs(slope - 10) < 1e-9
    assert abs(intercept) < 1e-9


def test_projection_overshoot_detected():
    start = datetime(2026, 6, 1, tzinfo=timezone.utc)
    end = datetime(2026, 6, 30, 23, 59, 59, tzinfo=timezone.utc)
    # ten days into the period, burning 100/day => projects ~3000 against 1500 limit
    series = [(start + timedelta(days=i), float(100 * i)) for i in range(1, 11)]
    proj = project(
        provider="test",
        series=series,
        limit=1500.0,
        period_start=start,
        period_end=end,
        now=start + timedelta(days=10),
    )
    assert proj.will_overshoot()
    assert proj.projected_total > 2500
    assert proj.days_until_cap is not None and proj.days_until_cap > 0


def test_projection_safe_pace():
    start = datetime(2026, 6, 1, tzinfo=timezone.utc)
    end = start + timedelta(days=30)
    # used 50/day, limit 10_000 — comfortably under
    series = [(start + timedelta(days=i), float(50 * i)) for i in range(1, 11)]
    proj = project(
        provider="test",
        series=series,
        limit=10_000.0,
        period_start=start,
        period_end=end,
        now=start + timedelta(days=10),
    )
    assert not proj.will_overshoot()
    assert proj.pct_burned < 10.0


def test_projection_single_point_falls_back_to_rate():
    start = datetime(2026, 6, 1, tzinfo=timezone.utc)
    end = start + timedelta(days=30)
    series = [(start + timedelta(days=5), 500.0)]
    proj = project(
        provider="test",
        series=series,
        limit=2000.0,
        period_start=start,
        period_end=end,
        now=start + timedelta(days=5),
    )
    # 500 over 5 days = 100/day, 30 days => 3000 — should overshoot
    assert proj.projected_total > 2000
    assert proj.will_overshoot()
