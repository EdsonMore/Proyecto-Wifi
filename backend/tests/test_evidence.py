from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.evidence import median, summarize_evidence
from app.main import app
from app.report import build_breach_report_pdf

T0 = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)


def _setup(client, headers, **plan):
    site = client.post("/api/v1/sites", json={"name": f"Sede evidencia {uuid4()}"}, headers=headers).json()
    if plan:
        response = client.patch(f"/api/v1/sites/{site['id']}", json=plan, headers=headers)
        assert response.status_code == 200, response.text
    token = f"token-{uuid4()}"
    agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "Agente", "token": token}, headers=headers).json()
    return site, agent, {"Authorization": f"Bearer {token}"}


def _send(client, agent, agent_headers, minutes, reachable, **extra):
    payload = {"captured_at": (T0 + timedelta(minutes=minutes)).isoformat(), "devices": [], "internet_reachable": reachable, **extra}
    response = client.post(f"/api/v1/agents/{agent['id']}/snapshots", json=payload, headers=agent_headers)
    assert response.status_code == 200, response.text


def test_median_handles_even_odd_and_empty():
    assert median([]) is None
    assert median([3.0, 1.0, 2.0]) == 2.0
    assert median([1.0, 2.0, 3.0, 10.0]) == 2.5


def test_summarize_evidence_compares_against_contract():
    result = summarize_evidence(
        reachability=[True, True, False, True],
        download_samples=[40.0, 50.0, 60.0],
        upload_samples=[5.0],
        contracted_download=100.0,
        contracted_upload=10.0,
        promised_availability=99.0,
    )
    assert result["availability"] == {"actual_percent": 75.0, "promised_percent": 99.0, "compliant": False, "samples": 4}
    assert result["speed"]["median_download_mbps"] == 50.0
    assert result["speed"]["download_percent_of_contract"] == 50.0
    assert result["speed"]["median_upload_mbps"] == 5.0
    assert result["speed"]["upload_percent_of_contract"] == 50.0


def test_summarize_evidence_without_contract_or_data():
    result = summarize_evidence([], [], [], None, None, None)
    assert result["availability"] == {"actual_percent": None, "promised_percent": None, "compliant": None, "samples": 0}
    assert result["speed"]["median_download_mbps"] is None
    assert result["speed"]["download_percent_of_contract"] is None


def test_site_stores_contracted_plan(session_headers):
    with TestClient(app) as client:
        site, _, _ = _setup(client, session_headers, download_mbps_contratado=100.0, upload_mbps_contratado=20.0, disponibilidad_prometida_pct=99.5)
        stored = client.get(f"/api/v1/sites/{site['id']}", headers=session_headers).json()
        assert stored["download_mbps_contratado"] == 100.0
        assert stored["upload_mbps_contratado"] == 20.0
        assert stored["disponibilidad_prometida_pct"] == 99.5


def test_contracted_plan_rejects_out_of_range(session_headers):
    with TestClient(app) as client:
        site, _, _ = _setup(client, session_headers)
        response = client.patch(f"/api/v1/sites/{site['id']}", json={"disponibilidad_prometida_pct": 120.0}, headers=session_headers)
        assert response.status_code == 422


def test_outages_are_recorded_as_intervals(session_headers):
    with TestClient(app) as client:
        site, agent, agent_headers = _setup(client, session_headers)
        _send(client, agent, agent_headers, 0, True)
        _send(client, agent, agent_headers, 1, False)
        _send(client, agent, agent_headers, 2, False)
        _send(client, agent, agent_headers, 6, True)
        _send(client, agent, agent_headers, 10, False)
        evidence = client.get(f"/api/v1/sites/{site['id']}/evidence", params={"from": T0.isoformat(), "to": (T0 + timedelta(minutes=20)).isoformat()}, headers=session_headers).json()
        outages = evidence["outages"]
        assert len(outages) == 2
        assert outages[0]["duration_seconds"] == 300
        assert outages[0]["ended_at"] is not None
        assert outages[1]["ended_at"] is None


def test_speed_tests_store_method_and_feed_evidence(session_headers):
    with TestClient(app) as client:
        site, agent, agent_headers = _setup(client, session_headers, download_mbps_contratado=100.0, upload_mbps_contratado=10.0, disponibilidad_prometida_pct=99.0)
        _send(client, agent, agent_headers, 0, True, download_mbps=40.0, upload_mbps=4.0, speed_method="cloudflare:avg3")
        _send(client, agent, agent_headers, 1, True, download_mbps=60.0, upload_mbps=6.0, speed_method="ovh:avg3")
        _send(client, agent, agent_headers, 2, True, download_mbps=99.0)
        evidence = client.get(f"/api/v1/sites/{site['id']}/evidence", params={"from": T0.isoformat(), "to": (T0 + timedelta(hours=1)).isoformat()}, headers=session_headers).json()
        assert [sample["method"] for sample in evidence["speed_samples"]] == ["cloudflare:avg3", "ovh:avg3"]
        assert evidence["speed"]["median_download_mbps"] == 50.0
        assert evidence["speed"]["download_percent_of_contract"] == 50.0
        assert evidence["availability"]["actual_percent"] == 100.0
        assert evidence["availability"]["compliant"] is True
        assert evidence["contract"] == {"download_mbps": 100.0, "upload_mbps": 10.0, "availability_percent": 99.0}


def test_evidence_filters_by_range(session_headers):
    with TestClient(app) as client:
        site, agent, agent_headers = _setup(client, session_headers)
        _send(client, agent, agent_headers, 0, False)
        _send(client, agent, agent_headers, 120, True)
        evidence = client.get(f"/api/v1/sites/{site['id']}/evidence", params={"from": (T0 + timedelta(minutes=60)).isoformat(), "to": (T0 + timedelta(minutes=180)).isoformat()}, headers=session_headers).json()
        assert evidence["availability"]["samples"] == 1
        assert evidence["availability"]["actual_percent"] == 100.0
        assert len(evidence["outages"]) == 1


def test_evidence_requires_session_and_valid_range(session_headers):
    with TestClient(app) as client:
        site, _, _ = _setup(client, session_headers)
        assert client.get(f"/api/v1/sites/{site['id']}/evidence").status_code == 401
        assert client.get("/api/v1/sites/no-existe/evidence", headers=session_headers).status_code == 404
        bad = client.get(f"/api/v1/sites/{site['id']}/evidence", params={"from": T0.isoformat(), "to": (T0 - timedelta(days=1)).isoformat()}, headers=session_headers)
        assert bad.status_code == 422


def test_evidence_pdf_endpoint(session_headers):
    with TestClient(app) as client:
        site, agent, agent_headers = _setup(client, session_headers, download_mbps_contratado=100.0)
        _send(client, agent, agent_headers, 0, False)
        response = client.get(f"/api/v1/sites/{site['id']}/evidence.pdf", params={"from": T0.isoformat()}, headers=session_headers)
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert response.content.startswith(b"%PDF-1.4")


def test_breach_pdf_paginates_long_outage_lists():
    evidence = {
        "site_name": "Sede",
        "from": T0.isoformat(),
        "to": (T0 + timedelta(days=30)).isoformat(),
        "contract": {"download_mbps": 100.0, "upload_mbps": None, "availability_percent": 99.0},
        "availability": {"actual_percent": 90.0, "promised_percent": 99.0, "compliant": False, "samples": 100},
        "speed": {"median_download_mbps": 40.0, "download_percent_of_contract": 40.0, "median_upload_mbps": None, "upload_percent_of_contract": None, "samples": 3},
        "total_outage_seconds": 6000,
        "outages": [{"started_at": T0.isoformat(), "ended_at": T0.isoformat(), "duration_seconds": 60}] * 100,
        "speed_samples": [],
    }
    pdf = build_breach_report_pdf(evidence)
    assert pdf.startswith(b"%PDF-1.4")
    assert b"/Count 3" in pdf
    assert b"INCUMPLIMIENTO" in pdf
