import importlib.util
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.models import Network, Site
from app.db import SessionLocal

spec = importlib.util.spec_from_file_location("agent_main", Path(__file__).parents[2] / "agent" / "main.py")
agent_main = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent_main)


def test_fingerprint_is_gateway_mac_from_arp():
    devices = [
        {"mac_address": "f8-b1-32-7e-f3-d1", "ip_address": "192.168.18.1"},
        {"mac_address": "aa-bb-cc-dd-ee-ff", "ip_address": "192.168.18.10"},
    ]
    assert agent_main.network_fingerprint(devices, "192.168.18.1") == "f8:b1:32:7e:f3:d1"
    assert agent_main.network_fingerprint(devices, "10.0.0.1") is None
    assert agent_main.network_fingerprint(devices, None) is None


def _send(client, agent_id, token, **payload):
    return client.post(f"/api/v1/agents/{agent_id}/snapshots", headers={"Authorization": f"Bearer {token}"}, json=payload)


def test_a_second_network_never_reuses_a_site_that_already_has_history(session_headers):
    with TestClient(app) as client:
        casa = client.post("/api/v1/sites", json={"name": f"Casa {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": casa["id"], "name": "Laptop", "token": token}, headers=session_headers).json()
        casa_fp = f"c0:00:00:00:00:{uuid4().hex[:2]}"
        trabajo_fp = f"c1:00:00:00:00:{uuid4().hex[:2]}"

        _send(client, agent["id"], token, devices=[{"mac_address": "AA:BB:CC:11:00:01"}], network_fingerprint=casa_fp, gateway_ip="192.168.18.1")
        _send(client, agent["id"], token, devices=[{"mac_address": "AA:BB:CC:11:00:02"}], network_fingerprint=trabajo_fp, gateway_ip="192.168.1.1")

        with SessionLocal() as db:
            casa_network = db.query(Network).filter(Network.fingerprint == casa_fp).one()
            trabajo_network = db.query(Network).filter(Network.fingerprint == trabajo_fp).one()
            assert casa_network.site_id == casa["id"]
            assert trabajo_network.site_id != casa["id"]
            assert db.get(Site, trabajo_network.site_id).name == "Red 192.168.1.1"


def test_network_does_not_take_over_a_site_with_previous_telemetry(session_headers):
    with TestClient(app) as client:
        casa = client.post("/api/v1/sites", json={"name": f"Casa previa {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": casa["id"], "name": "Laptop", "token": token}, headers=session_headers).json()

        _send(client, agent["id"], token, devices=[{"mac_address": "AA:BB:CC:12:00:01"}], internet_reachable=True)

        nueva_fp = f"c2:00:00:00:00:{uuid4().hex[:2]}"
        _send(client, agent["id"], token, devices=[{"mac_address": "AA:BB:CC:12:00:02"}], network_fingerprint=nueva_fp, gateway_ip="10.9.0.1")

        with SessionLocal() as db:
            network = db.query(Network).filter(Network.fingerprint == nueva_fp).one()
            assert network.site_id != casa["id"]
            assert db.get(Site, network.site_id).name == "Red 10.9.0.1"


def test_same_gateway_always_goes_to_same_site_and_new_network_creates_site(session_headers):
    with TestClient(app) as client:
        origin = client.post("/api/v1/sites", json={"name": f"Casa {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": origin["id"], "name": "Laptop", "token": token}, headers=session_headers).json()
        casa_fp = f"aa:00:00:00:00:{uuid4().hex[:2]}"
        u_fp = f"bb:00:00:00:00:{uuid4().hex[:2]}"

        _send(client, agent["id"], token, devices=[{"mac_address": "AA:BB:CC:00:00:01"}], network_fingerprint=casa_fp, gateway_ip="192.168.18.1")
        _send(client, agent["id"], token, devices=[{"mac_address": "AA:BB:CC:00:00:02"}], network_fingerprint=u_fp, gateway_ip="10.5.0.1")
        _send(client, agent["id"], token, devices=[{"mac_address": "AA:BB:CC:00:00:03"}], network_fingerprint=casa_fp, gateway_ip="192.168.18.1")

        with SessionLocal() as db:
            casa_site = db.get(Network, 1) and None
            casa_network = db.query(Network).filter(Network.fingerprint == casa_fp).one()
            u_network = db.query(Network).filter(Network.fingerprint == u_fp).one()
            assert casa_network.site_id == origin["id"]
            assert u_network.site_id != origin["id"]
            new_site = db.get(Site, u_network.site_id)
            assert new_site.name == "Red 10.5.0.1"


def test_snapshot_without_fingerprint_keeps_agent_site(session_headers):
    with TestClient(app) as client:
        origin = client.post("/api/v1/sites", json={"name": f"Sin red {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": origin["id"], "name": "A", "token": token}, headers=session_headers).json()
        response = _send(client, agent["id"], token, devices=[{"mac_address": "AA:BB:CC:00:00:09"}])
        assert response.status_code == 200
        dashboard = client.get("/api/v1/dashboard", headers=session_headers).json()
        assert any(item["id"] == origin["id"] and item["device_count"] == 1 for item in dashboard)
