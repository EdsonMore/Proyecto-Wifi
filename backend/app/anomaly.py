from collections import Counter
from datetime import datetime

MIN_LEARNING_EVENTS = 50
RARE_HOUR_SHARE = 0.05


def hourly_profile(events: list[datetime]) -> dict[int, int]:
    counts = Counter(event.hour for event in events)
    return {hour: counts.get(hour, 0) for hour in range(24)}


def is_unusual_arrival(history: list[datetime], arrival: datetime) -> bool:
    if len(history) < MIN_LEARNING_EVENTS:
        return False
    profile = hourly_profile(history)
    total = sum(profile.values())
    return profile[arrival.hour] / total < RARE_HOUR_SHARE
