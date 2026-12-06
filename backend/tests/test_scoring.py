from app.scoring import continuity_score


def test_perfect_site_scores_100():
    assert continuity_score(availability_percent=100, latency_ms=20, download_mbps=150, incidents=0) == 100


def test_offline_history_scores_low():
    assert continuity_score(availability_percent=0, latency_ms=900, download_mbps=1, incidents=10) == 0


def test_unmeasured_speed_is_neutral_not_zero():
    assert continuity_score(availability_percent=100, latency_ms=20, download_mbps=None, incidents=0) == 92


def test_incidents_reduce_score():
    clean = continuity_score(availability_percent=100, latency_ms=20, download_mbps=100, incidents=0)
    noisy = continuity_score(availability_percent=100, latency_ms=20, download_mbps=100, incidents=3)
    assert noisy < clean


def test_score_is_always_between_0_and_100():
    assert 0 <= continuity_score(availability_percent=50, latency_ms=None, download_mbps=None, incidents=99) <= 100
