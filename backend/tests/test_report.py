from app.report import build_site_report_pdf


def test_report_is_a_valid_pdf_with_site_name():
    pdf = build_site_report_pdf(
        site_name="Sede Central",
        location="Piura",
        status="online",
        internet_status="healthy",
        latency_ms=25.5,
        download_mbps=88.0,
        availability_percent=99.5,
        present_devices=[("AA:BB:CC:DD:EE:01", "192.168.1.10", "router")],
    )
    assert pdf.startswith(b"%PDF-1.4")
    assert pdf.rstrip().endswith(b"%%EOF")
    assert b"Sede Central" in pdf


def test_report_escapes_parentheses_in_text():
    pdf = build_site_report_pdf(
        site_name="Sede (Norte)",
        location="",
        status="offline",
        internet_status="unknown",
        latency_ms=None,
        download_mbps=None,
        availability_percent=0,
        present_devices=[],
    )
    assert b"Sede \\(Norte\\)" in pdf
