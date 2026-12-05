import argparse
import json
import platform
import ipaddress
import subprocess
import socket
import time
from datetime import datetime, timezone

import httpx


def parse_arp_output(output: str) -> list[dict]:
    devices = {}
    for line in output.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        ip, mac = parts[0], parts[1]
        try:
            parsed_ip = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if parsed_ip.is_multicast or parsed_ip.is_unspecified or parsed_ip.is_reserved or parsed_ip.is_loopback:
            continue
        if mac.count("-") != 5 and mac.count(":") != 5:
            continue
        normalized_mac = mac.replace(":", "-").lower()
        if normalized_mac == "ff-ff-ff-ff-ff-ff" or normalized_mac.startswith(("01-00-5e-", "33-33-")):
            continue
        devices[normalized_mac] = {
            "mac_address": normalized_mac,
            "ip_address": ip,
            "hostname": None,
            "category": "unknown",
        }
    return list(devices.values())


def discover_devices() -> list[dict]:
    try:
        output = subprocess.check_output(["arp", "-a"], text=True, timeout=5, stderr=subprocess.DEVNULL)
    except (FileNotFoundError, subprocess.SubprocessError):
        return []
    return parse_arp_output(output)


def check_internet() -> tuple[bool, float | None]:
    started = time.perf_counter()
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=3):
            return True, round((time.perf_counter() - started) * 1000, 2)
    except OSError:
        return False, None


def build_snapshot(devices: list[dict], internet_reachable: bool | None = None, latency_ms: float | None = None) -> dict:
    return {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "devices": devices,
        "internet_reachable": internet_reachable,
        "latency_ms": latency_ms,
    }


def send_snapshot(base_url: str, agent_id: str, token: str, snapshot: dict) -> None:
    response = httpx.post(
        f"{base_url.rstrip('/')}/api/v1/agents/{agent_id}/snapshots",
        json=snapshot,
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    if response.is_error:
        raise RuntimeError(f"El servidor rechazó la telemetría ({response.status_code}): {response.text}")


def run_agent(base_url: str, agent_id: str, token: str, interval: int) -> None:
    while True:
        devices = discover_devices()
        internet_reachable, latency_ms = check_internet()
        send_snapshot(base_url, agent_id, token, build_snapshot(devices, internet_reachable, latency_ms))
        internet_text = f"Internet OK ({latency_ms} ms)" if internet_reachable else "Internet sin conexión"
        print(f"Telemetría enviada: {len(devices)} dispositivos | {internet_text}", flush=True)
        time.sleep(max(interval, 1))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server")
    parser.add_argument("--agent-id")
    parser.add_argument("--token")
    parser.add_argument("--interval", type=int, default=10)
    args = parser.parse_args()
    if args.server and args.agent_id and args.token:
        run_agent(args.server, args.agent_id, args.token, args.interval)
    else:
        print(json.dumps({"platform": platform.system(), **build_snapshot(discover_devices())}))


if __name__ == "__main__":
    main()
