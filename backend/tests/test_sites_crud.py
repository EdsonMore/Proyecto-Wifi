from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def _viewer_headers(client: TestClient, session_headers: dict) -> dict:
    email = f"viewer-{uuid4()}@test.local"
    client.post("/api/v1/auth/users", json={"email": email, "password": "clave-segura-123", "role": "viewer"}, headers=session_headers)
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "clave-segura-123"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_list_sites_requires_session(session_headers):
    with TestClient(app) as client:
        assert client.get("/api/v1/sites").status_code == 401
        assert client.get("/api/v1/sites", headers=session_headers).status_code == 200


def test_get_site_returns_its_data(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede Get {uuid4()}", "location": "Lima"}, headers=session_headers).json()
        response = client.get(f"/api/v1/sites/{site['id']}", headers=session_headers)
        assert response.status_code == 200
        assert response.json()["location"] == "Lima"


def test_admin_can_edit_site_name_and_location(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede Edit {uuid4()}"}, headers=session_headers).json()
        response = client.patch(
            f"/api/v1/sites/{site['id']}",
            json={"name": "Sede Renombrada", "location": "Arequipa"},
            headers=session_headers,
        )
        assert response.status_code == 200
        assert response.json()["name"] == "Sede Renombrada"
        assert response.json()["location"] == "Arequipa"


def test_viewer_cannot_edit_or_delete_sites(session_headers):
    with TestClient(app) as client:
        viewer = _viewer_headers(client, session_headers)
        site = client.post("/api/v1/sites", json={"name": f"Sede Protegida {uuid4()}"}, headers=session_headers).json()
        assert client.patch(f"/api/v1/sites/{site['id']}", json={"name": "X"}, headers=viewer).status_code == 403
        assert client.delete(f"/api/v1/sites/{site['id']}", headers=viewer).status_code == 403


def test_admin_delete_removes_site_and_its_agents(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede Borrar {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        assert client.delete(f"/api/v1/sites/{site['id']}", headers=session_headers).status_code == 204
        assert client.get(f"/api/v1/sites/{site['id']}", headers=session_headers).status_code == 404
        snapshot = client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers={"Authorization": f"Bearer {token}"},
            json={"devices": []},
        )
        assert snapshot.status_code == 404


def test_unknown_site_returns_404_on_edit(session_headers):
    with TestClient(app) as client:
        assert client.patch("/api/v1/sites/no-existe", json={"name": "X"}, headers=session_headers).status_code == 404
