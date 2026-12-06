from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_report_endpoint_requires_session(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede PDF {uuid4()}"}, headers=session_headers).json()
        assert client.get(f"/api/v1/sites/{site['id']}/report.pdf").status_code == 401


def test_report_endpoint_returns_pdf_attachment(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede PDF {uuid4()}"}, headers=session_headers).json()
        response = client.get(f"/api/v1/sites/{site['id']}/report.pdf", headers=session_headers)
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert "attachment" in response.headers["content-disposition"]
        assert response.content.startswith(b"%PDF-1.4")


def test_report_endpoint_unknown_site_returns_404(session_headers):
    with TestClient(app) as client:
        assert client.get("/api/v1/sites/no-existe/report.pdf", headers=session_headers).status_code == 404
