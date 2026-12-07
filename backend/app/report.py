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


LINES_PER_PAGE = 52


def _page_stream(lines: list[str], title_first: bool) -> bytes:
    content_lines = ["BT", "50 790 Td", "14 TL"]
    for index, line in enumerate(lines):
        content_lines.append(f"/F1 {'16' if title_first and index == 0 else '12'} Tf")
        content_lines.append(f"({_escape(line)}) Tj T*")
    content_lines.append("ET")
    return "\n".join(content_lines).encode("latin-1", errors="replace")


def _pdf_from_lines(lines: list[str]) -> bytes:
    pages = [lines[index : index + LINES_PER_PAGE] for index in range(0, len(lines), LINES_PER_PAGE)] or [[]]
    font_ref = 3 + 2 * len(pages)
    kids = " ".join(f"{3 + 2 * index} 0 R" for index in range(len(pages)))
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode()]
    for index, page_lines in enumerate(pages):
        stream = _page_stream(page_lines, index == 0)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {4 + 2 * index} 0 R /Resources << /Font << /F1 {font_ref} 0 R >> >> >>".encode())
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")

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
    return _pdf_from_lines(_lines_for_report(site_name, location, status, internet_status, latency_ms, download_mbps, availability_percent, present_devices))


def _value(value, unit: str) -> str:
    return f"{value}{unit}" if value is not None else "no registrado"


def _duration(seconds: int | None) -> str:
    if seconds is None:
        return "en curso"
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}h {minutes:02d}m {secs:02d}s"


def _stamp(iso: str | None) -> str:
    return iso[:19].replace("T", " ") if iso else "en curso"


def build_breach_report_pdf(evidence: dict) -> bytes:
    contract = evidence["contract"]
    availability = evidence["availability"]
    speed = evidence["speed"]
    verdict = {True: "CUMPLE", False: "NO CUMPLE", None: "sin datos suficientes"}[availability["compliant"]]
    lines = [
        "INFORME DE INCUMPLIMIENTO DEL SERVICIO DE INTERNET",
        f"Sede: {evidence['site_name']}",
        f"Periodo (UTC): {_stamp(evidence['from'])} a {_stamp(evidence['to'])}",
        f"Generado: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC",
        "",
        "PLAN CONTRATADO",
        f"  Descarga: {_value(contract['download_mbps'], ' Mbps')}",
        f"  Subida: {_value(contract['upload_mbps'], ' Mbps')}",
        f"  Disponibilidad prometida: {_value(contract['availability_percent'], '%')}",
        "",
        "DISPONIBILIDAD",
        f"  Real: {_value(availability['actual_percent'], '%')} sobre {availability['samples']} mediciones",
        f"  Resultado frente a lo prometido: {verdict}",
        f"  Caidas registradas: {len(evidence['outages'])} (total {_duration(evidence['total_outage_seconds'])})",
        "",
        "VELOCIDAD (mediana de las pruebas)",
        f"  Descarga: {_value(speed['median_download_mbps'], ' Mbps')} = {_value(speed['download_percent_of_contract'], '%')} de lo contratado",
        f"  Subida: {_value(speed['median_upload_mbps'], ' Mbps')} = {_value(speed['upload_percent_of_contract'], '%')} de lo contratado",
        f"  Pruebas de velocidad: {speed['samples']}",
        "",
        "DETALLE DE CAIDAS (inicio / fin / duracion)",
    ]
    lines += [f"  {_stamp(row['started_at'])}  /  {_stamp(row['ended_at'])}  /  {_duration(row['duration_seconds'])}" for row in evidence["outages"]] or ["  Ninguna"]
    lines += ["", "MUESTRAS DE VELOCIDAD (fecha / bajada / subida / metodo)"]
    lines += [
        f"  {_stamp(row['measured_at'])}  /  {_value(row['download_mbps'], ' Mbps')}  /  {_value(row['upload_mbps'], ' Mbps')}  /  {row['method']}"
        for row in evidence["speed_samples"]
    ] or ["  Ninguna"]
    return _pdf_from_lines(lines)
