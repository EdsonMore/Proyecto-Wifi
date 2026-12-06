import argparse
import hashlib
import json
import os
import platform
import ipaddress
import subprocess
import socket
import time
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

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


def resolve_hostname(ip: str) -> str | None:
    try:
        name = socket.gethostbyaddr(ip)[0]
    except OSError:
        return None
    return None if name == ip else name[:255]


def enrich_hostnames(devices: list[dict]) -> list[dict]:
    with ThreadPoolExecutor(max_workers=16) as pool:
        names = list(pool.map(lambda device: resolve_hostname(device["ip_address"]) if device.get("ip_address") else None, devices))
    for device, name in zip(devices, names):
        if name:
            device["hostname"] = name
    return devices


def discover_devices() -> list[dict]:
    try:
        output = subprocess.check_output(["arp", "-a"], text=True, timeout=5, stderr=subprocess.DEVNULL)
    except (FileNotFoundError, subprocess.SubprocessError):
        return []
    return enrich_hostnames(parse_arp_output(output))


def check_internet() -> tuple[bool, float | None]:
    started = time.perf_counter()
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=3):
            return True, round((time.perf_counter() - started) * 1000, 2)
    except OSError:
        return False, None


AGENT_VERSION = "1.1.0"
SPEED_TEST_URL = "https://speed.cloudflare.com/__down?bytes=5000000"


def _version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.strip().split("."))


def is_newer(candidate: str, current: str) -> bool:
    return _version_tuple(candidate) > _version_tuple(current)


def verify_and_install(payload: bytes, expected_sha256: str, target: Path) -> bool:
    if not expected_sha256:
        return False
    if hashlib.sha256(payload).hexdigest() != expected_sha256.lower():
        return False
    temporary = target.with_suffix(target.suffix + ".new")
    temporary.write_bytes(payload)
    os.replace(temporary, target)
    return True


def measure_download_mbps(url: str = SPEED_TEST_URL, timeout: float = 15.0) -> float | None:
    started = time.perf_counter()
    received = 0
    try:
        with httpx.stream("GET", url, timeout=timeout, follow_redirects=True) as response:
            response.raise_for_status()
            for chunk in response.iter_bytes():
                received += len(chunk)
    except httpx.HTTPError:
        return None
    elapsed = time.perf_counter() - started
    if received == 0 or elapsed <= 0:
        return None
    return round((received * 8) / elapsed / 1_000_000, 2)


def default_gateway_ip() -> str | None:
    try:
        if platform.system() == "Windows":
            output = subprocess.check_output(["route", "print", "0.0.0.0"], text=True, timeout=5, stderr=subprocess.DEVNULL)
            for line in output.splitlines():
                parts = line.split()
                if len(parts) >= 3 and parts[0] == "0.0.0.0" and parts[1] == "0.0.0.0":
                    return parts[2]
        else:
            output = subprocess.check_output(["ip", "route", "show", "default"], text=True, timeout=5, stderr=subprocess.DEVNULL)
            parts = output.split()
            return parts[parts.index("via") + 1] if "via" in parts else None
    except (FileNotFoundError, subprocess.SubprocessError, ValueError, IndexError):
        return None
    return None


def network_fingerprint(devices: list[dict], gateway_ip: str | None) -> str | None:
    if not gateway_ip:
        return None
    for device in devices:
        if device.get("ip_address") == gateway_ip:
            return device["mac_address"].replace("-", ":").lower()
    return None


def build_snapshot(
    devices: list[dict],
    internet_reachable: bool | None = None,
    latency_ms: float | None = None,
    download_mbps: float | None = None,
    gateway_ip: str | None = None,
) -> dict:
    gateway = gateway_ip or default_gateway_ip()
    return {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "devices": devices,
        "internet_reachable": internet_reachable,
        "latency_ms": latency_ms,
        "download_mbps": download_mbps,
        "gateway_ip": gateway,
        "network_fingerprint": network_fingerprint(devices, gateway),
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


def check_for_update(base_url: str, target: Path = Path(__file__)) -> bool:
    try:
        release = httpx.get(f"{base_url.rstrip('/')}/api/v1/agent/release", timeout=10).json()
        if not is_newer(release["version"], AGENT_VERSION):
            return False
        payload = httpx.get(f"{base_url.rstrip('/')}{release['url']}", timeout=30).content
        installed = verify_and_install(payload, release["sha256"], target)
    except (httpx.HTTPError, KeyError, ValueError):
        return False
    if installed:
        print(f"Agente actualizado a {release['version']}. Reinicia el agente para usar la nueva versión.", flush=True)
    return installed


def run_agent(base_url: str, agent_id: str, token: str, interval: int, speed_every: int = 6) -> None:
    cycle = 0
    download_mbps = None
    check_for_update(base_url)
    while True:
        started = time.perf_counter()
        devices = discover_devices()
        internet_reachable, latency_ms = check_internet()
        if internet_reachable and cycle % speed_every == 0:
            download_mbps = measure_download_mbps()
        send_snapshot(base_url, agent_id, token, build_snapshot(devices, internet_reachable, latency_ms, download_mbps))
        internet_text = f"Internet OK ({latency_ms} ms, {download_mbps} Mbps)" if internet_reachable else "Internet sin conexión"
        print(f"Telemetría enviada: {len(devices)} dispositivos | {internet_text}", flush=True)
        cycle += 1
        time.sleep(max(max(interval, 1) - (time.perf_counter() - started), 0.5))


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
