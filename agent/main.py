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


SCAN_PORTS = (80, 443, 445, 139, 22, 62078)
RECENT_SECONDS = 300


def local_ipv4() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("1.1.1.1", 80))
            return probe.getsockname()[0]
    except OSError:
        return None


def _probe(ip: str, ports: tuple[int, ...], timeout: float) -> bool:
    for port in ports:
        try:
            with socket.create_connection((ip, port), timeout=timeout):
                return True
        except ConnectionRefusedError:
            return True
        except OSError:
            continue
    return False


def sweep_subnet(local_ip: str | None, ports: tuple[int, ...] = SCAN_PORTS, workers: int = 64, timeout: float = 0.3) -> int:
    if not local_ip:
        return 0
    network = ipaddress.ip_network(f"{local_ip}/24", strict=False)
    hosts = [str(host) for host in network.hosts() if str(host) != local_ip]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return sum(pool.map(lambda ip: _probe(ip, ports, timeout), hosts))


def merge_recent(recent: dict, devices: list[dict], now: float, ttl: float = RECENT_SECONDS) -> list[dict]:
    for device in devices:
        recent[device["mac_address"]] = (device, now)
    for mac in [mac for mac, (_, seen) in recent.items() if now - seen > ttl]:
        del recent[mac]
    return [device for device, _ in recent.values()]


def parse_ssid(output: str) -> str | None:
    for line in output.splitlines():
        key, separator, value = line.partition(":")
        if separator and key.strip() == "SSID" and value.strip():
            return value.strip()[:64]
    return None


def current_ssid() -> str | None:
    try:
        if platform.system() == "Windows":
            return parse_ssid(subprocess.check_output(["netsh", "wlan", "show", "interfaces"], text=True, timeout=5, stderr=subprocess.DEVNULL, errors="replace"))
        name = subprocess.check_output(["iwgetid", "-r"], text=True, timeout=5, stderr=subprocess.DEVNULL).strip()
        return name[:64] or None
    except (FileNotFoundError, subprocess.SubprocessError):
        return None


def discover_devices(scan: bool = False) -> list[dict]:
    if scan:
        sweep_subnet(local_ipv4())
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


AGENT_VERSION = "1.3.0"
SPEED_TEST_URL = "https://speed.cloudflare.com/__down?bytes=5000000"
SPEED_SOURCES = (("cloudflare", SPEED_TEST_URL), ("ovh", "https://proof.ovh.net/files/10Mb.dat"))
UPLOAD_TEST_URL = "https://speed.cloudflare.com/__up"
SPEED_SAMPLES = 3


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


def measure_upload_mbps(url: str = UPLOAD_TEST_URL, size: int = 2_000_000, timeout: float = 15.0) -> float | None:
    started = time.perf_counter()
    try:
        httpx.post(url, content=b"0" * size, timeout=timeout).raise_for_status()
    except httpx.HTTPError:
        return None
    elapsed = time.perf_counter() - started
    return round((size * 8) / elapsed / 1_000_000, 2) if elapsed > 0 else None


def _average(samples: list[float | None]) -> float | None:
    valid = [sample for sample in samples if sample is not None]
    return round(sum(valid) / len(valid), 2) if valid else None


def run_speed_test(sources=SPEED_SOURCES, samples: int = SPEED_SAMPLES, download=measure_download_mbps, upload=measure_upload_mbps) -> dict:
    for name, url in sources:
        results = [download(url) for _ in range(samples)]
        valid = [value for value in results if value is not None]
        if valid:
            return {
                "download_mbps": _average(valid),
                "upload_mbps": _average([upload() for _ in range(samples)]),
                "speed_method": f"{name}:avg{len(valid)}",
            }
    return {"download_mbps": None, "upload_mbps": None, "speed_method": None}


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
    upload_mbps: float | None = None,
    speed_method: str | None = None,
    network_name: str | None = None,
) -> dict:
    gateway = gateway_ip or default_gateway_ip()
    return {
        "network_name": network_name,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "devices": devices,
        "internet_reachable": internet_reachable,
        "latency_ms": latency_ms,
        "download_mbps": download_mbps,
        "upload_mbps": upload_mbps,
        "speed_method": speed_method,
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


def run_agent(base_url: str, agent_id: str, token: str, interval: int, speed_every: int = 6, scan: bool = False) -> None:
    cycle = 0
    recent: dict = {}
    check_for_update(base_url)
    while True:
        started = time.perf_counter()
        devices = merge_recent(recent, discover_devices(scan), time.monotonic())
        internet_reachable, latency_ms = check_internet()
        speed = run_speed_test() if internet_reachable and cycle % speed_every == 0 else {}
        send_snapshot(base_url, agent_id, token, build_snapshot(devices, internet_reachable, latency_ms, network_name=current_ssid(), **speed))
        speed_text = f", {speed['download_mbps']} Mbps via {speed['speed_method']}" if speed.get("speed_method") else ""
        internet_text = f"Internet OK ({latency_ms} ms{speed_text})" if internet_reachable else "Internet sin conexión"
        print(f"Telemetría enviada: {len(devices)} dispositivos | {internet_text}", flush=True)
        cycle += 1
        time.sleep(max(max(interval, 1) - (time.perf_counter() - started), 0.5))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server")
    parser.add_argument("--agent-id")
    parser.add_argument("--token")
    parser.add_argument("--interval", type=int, default=10)
    parser.add_argument("--scan", action="store_true", help="barre la subred /24 antes de leer la tabla ARP")
    args = parser.parse_args()
    if args.server and args.agent_id and args.token:
        run_agent(args.server, args.agent_id, args.token, args.interval, scan=args.scan)
    else:
        print(json.dumps({"platform": platform.system(), **build_snapshot(discover_devices(args.scan), network_name=current_ssid())}))


if __name__ == "__main__":
    main()
