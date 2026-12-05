from datetime import datetime, timezone


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _lines_for_report(site_name, location, status, internet_status, latency_ms, download_mbps, availability_percent, present_devices) -> list[str]:
    internet_label = {"healthy": "Operativo", "down": "Sin conexión"}.get(internet_status, "Sin medir")
    status_label = {"online": "Operativa", "degraded": "Degradada", "offline": "Sin señal"}.get(status, status)
    lines = [
        "INFORME DE CONTINUIDAD OPERATIVA",
        f"Sede: {site_name}",
        f"Ubicación: {location or 'No configurada'}",
        f"Estado: {status_label}",
        f"Internet: {internet_label}",
        f"Latencia: {latency_ms} ms" if latency_ms is not None else "Latencia: sin medir",
        f"Velocidad de descarga: {download_mbps} Mbps" if download_mbps is not None else "Velocidad de descarga: sin medir",
        f"Disponibilidad: {availability_percent}%",
        f"Generado: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC",
        "",
        f"Equipos activos ({len(present_devices)}):",
    ]
    lines += [f"  {mac}  {ip or '-'}  {device_type}" for mac, ip, device_type in present_devices] or ["  Ninguno"]
    return lines


def build_site_report_pdf(
    site_name: str,
    location: str,
    status: str,
    internet_status: str,
    latency_ms: float | None,
    download_mbps: float | None,
    availability_percent: float,
    present_devices: list[tuple[str, str | None, str]],
) -> bytes:
    lines = _lines_for_report(site_name, location, status, internet_status, latency_ms, download_mbps, availability_percent, present_devices)
    content_lines = ["BT", "/F1 12 Tf", "50 790 Td", "14 TL"]
    for index, line in enumerate(lines):
        font_size = "16" if index == 0 else "12"
        content_lines.append(f"/F1 {font_size} Tf")
        content_lines.append(f"({_escape(line)}) Tj T*")
    content_lines.append("ET")
    stream = "\n".join(content_lines).encode("latin-1", errors="replace")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_offset = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode()
    return bytes(out)
