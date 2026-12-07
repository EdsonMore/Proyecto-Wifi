import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "agent"))

import main as agent_main

NETSH_ES = """
Hay 1 interfaz en el sistema:

    Nombre                 : Wi-Fi
    Descripción            : Intel(R) Wi-Fi 6 AX201 160MHz
    GUID                   : 1a2b3c4d-0000-0000-0000-000000000000
    Dirección física       : aa:bb:cc:dd:ee:ff
    Estado                 : conectado
    SSID                   : Oficina: Piso 2
    AP BSSID               : 11:22:33:44:55:66
    Tipo de red            : Infraestructura
"""


def _device(mac):
    return {"mac_address": mac, "ip_address": "192.168.1.9", "hostname": None, "category": "unknown"}


def test_parse_ssid_ignores_bssid_and_keeps_colons():
    assert agent_main.parse_ssid(NETSH_ES) == "Oficina: Piso 2"


def test_parse_ssid_when_disconnected():
    assert agent_main.parse_ssid("    Estado                 : desconectado\n") is None


def test_merge_recent_keeps_devices_for_five_minutes():
    recent = {}
    agent_main.merge_recent(recent, [_device("a"), _device("b")], now=0)
    assert {d["mac_address"] for d in agent_main.merge_recent(recent, [_device("a")], now=120)} == {"a", "b"}
    assert {d["mac_address"] for d in agent_main.merge_recent(recent, [_device("a")], now=301)} == {"a"}


def test_sweep_probes_every_host_with_thread_limit(monkeypatch):
    attempts = []

    class Accepted:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_connect(address, timeout):
        attempts.append(address)
        ip, port = address
        if ip == "192.168.1.1":
            return Accepted()
        if ip == "192.168.1.2":
            raise ConnectionRefusedError
        raise TimeoutError

    monkeypatch.setattr(agent_main.socket, "create_connection", fake_connect)
    responsive = agent_main.sweep_subnet("192.168.1.50", ports=(80, 443), workers=8, timeout=0.01)
    assert responsive == 2
    probed_hosts = {ip for ip, _ in attempts}
    assert len(probed_hosts) == 253
    assert "192.168.1.50" not in probed_hosts


def test_sweep_without_local_ip_does_nothing():
    assert agent_main.sweep_subnet(None) == 0


def test_snapshot_carries_network_name():
    assert agent_main.build_snapshot([], gateway_ip="192.168.1.1", network_name="Oficina")["network_name"] == "Oficina"
