from datetime import datetime, timezone

from app.anomaly import is_unusual_arrival, hourly_profile


def _at(hour: int) -> datetime:
    return datetime(2026, 11, 10, hour, 0, tzinfo=timezone.utc)


def test_profile_counts_events_per_hour():
    profile = hourly_profile([_at(9), _at(9), _at(14)])
    assert profile[9] == 2 and profile[14] == 1 and sum(profile.values()) == 3


def test_new_device_at_usual_hour_is_not_unusual():
    history = [_at(9)] * 60 + [_at(10)] * 40
    assert is_unusual_arrival(history, arrival=_at(9)) is False


def test_new_device_at_rare_hour_is_unusual():
    history = [_at(9)] * 60 + [_at(10)] * 40
    assert is_unusual_arrival(history, arrival=_at(3)) is True


def test_young_site_never_alerts():
    history = [_at(9)] * 10
    assert is_unusual_arrival(history, arrival=_at(3)) is False
