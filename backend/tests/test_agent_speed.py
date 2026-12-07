import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "agent"))

import main as agent_main

SOURCES = (("primaria", "http://a"), ("respaldo", "http://b"))


def test_speed_test_averages_three_samples_from_first_source():
    calls = []

    def download(url):
        calls.append(url)
        return {1: 10.0, 2: 20.0, 3: 30.0}[len(calls)]

    result = agent_main.run_speed_test(SOURCES, download=download, upload=lambda: 5.0)
    assert result == {"download_mbps": 20.0, "upload_mbps": 5.0, "speed_method": "primaria:avg3"}
    assert calls == ["http://a"] * 3


def test_speed_test_falls_back_to_second_source():
    result = agent_main.run_speed_test(SOURCES, download=lambda url: None if url == "http://a" else 40.0, upload=lambda: None)
    assert result == {"download_mbps": 40.0, "upload_mbps": None, "speed_method": "respaldo:avg3"}


def test_speed_test_ignores_failed_samples_and_reports_count():
    values = iter([None, 50.0, 70.0])
    result = agent_main.run_speed_test(SOURCES, download=lambda url: next(values), upload=lambda: 8.0)
    assert result["download_mbps"] == 60.0
    assert result["speed_method"] == "primaria:avg2"


def test_speed_test_without_any_source():
    result = agent_main.run_speed_test(SOURCES, download=lambda url: None, upload=lambda: 1.0)
    assert result == {"download_mbps": None, "upload_mbps": None, "speed_method": None}


def test_snapshot_carries_speed_fields():
    snapshot = agent_main.build_snapshot([], True, 10.0, 50.0, gateway_ip="192.168.1.1", upload_mbps=5.0, speed_method="primaria:avg3")
    assert snapshot["upload_mbps"] == 5.0
    assert snapshot["speed_method"] == "primaria:avg3"
