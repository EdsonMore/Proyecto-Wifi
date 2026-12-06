from datetime import datetime, timezone

from app.sla import monthly_sla


def _m(year, month, day, reachable):
    return {"measured_at": datetime(year, month, day, 12, tzinfo=timezone.utc), "internet_reachable": reachable}


def test_monthly_availability_and_compliance():
    measurements = [_m(2026, 11, d, True) for d in range(1, 31)]
    result = monthly_sla(measurements, target_percent=99.5)
    assert result == [{"month": "2026-11", "samples": 30, "availability_percent": 100.0, "target_percent": 99.5, "compliant": True}]


def test_month_below_target_is_not_compliant():
    measurements = [_m(2026, 10, d, d % 2 == 0) for d in range(1, 21)]
    result = monthly_sla(measurements, target_percent=99.5)
    assert result[0]["month"] == "2026-10"
    assert result[0]["availability_percent"] == 50.0
    assert result[0]["compliant"] is False


def test_months_are_sorted_newest_first_and_grouped():
    measurements = [_m(2026, 9, 1, True), _m(2026, 11, 1, True), _m(2026, 9, 2, False)]
    result = monthly_sla(measurements, target_percent=99.5)
    assert [item["month"] for item in result] == ["2026-11", "2026-09"]
    assert result[1]["samples"] == 2


def test_empty_history_returns_no_months():
    assert monthly_sla([], target_percent=99.5) == []
