import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "agent"))

from main import build_snapshot, parse_arp_output


def test_build_snapshot_has_timestamp_and_devices():
    snapshot = build_snapshot([])
    assert snapshot["devices"] == []
    assert "captured_at" in snapshot


def test_parse_arp_output_filters_non_unicast_and_duplicates():
    output = """
Interface: 192.168.18.10 --- 0x12
  Internet Address      Physical Address      Type
  192.168.18.1          f8-b1-32-7e-f3-d1     dynamic
  192.168.18.1          f8-b1-32-7e-f3-d1     dynamic
  192.168.18.255        ff-ff-ff-ff-ff-ff     static
  224.0.0.251           01-00-5e-00-00-fb     static
"""

    devices = parse_arp_output(output)

    assert devices == [{
        "mac_address": "f8-b1-32-7e-f3-d1",
        "ip_address": "192.168.18.1",
        "hostname": None,
        "category": "unknown",
    }]
