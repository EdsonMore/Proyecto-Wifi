NEUTRAL_SPEED_SCORE = 50


def _latency_score(latency_ms: float | None) -> float:
    if latency_ms is None:
        return 50
    if latency_ms <= 50:
        return 100
    if latency_ms >= 300:
        return 0
    return round(100 * (300 - latency_ms) / 250, 2)


def _speed_score(download_mbps: float | None) -> float:
    if download_mbps is None:
        return NEUTRAL_SPEED_SCORE
    return min(100.0, round(download_mbps, 2))


def _incident_score(incidents: int) -> float:
    return max(0.0, 100.0 - incidents * 20.0)


def continuity_score(availability_percent: float, latency_ms: float | None, download_mbps: float | None, incidents: int) -> int:
    weighted = (
        availability_percent * 0.40
        + _latency_score(latency_ms) * 0.20
        + _speed_score(download_mbps) * 0.15
        + _incident_score(incidents) * 0.25
    )
    return int(round(max(0.0, min(100.0, weighted))))
