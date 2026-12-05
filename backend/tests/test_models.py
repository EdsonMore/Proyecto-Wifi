from pydantic import ValidationError
import pytest

from app.schemas import SnapshotDevice, SnapshotIn


def test_snapshot_rejects_invalid_mac():
    with pytest.raises(ValidationError):
        SnapshotDevice(mac_address="not-a-mac", ip_address="192.168.1.10")


def test_snapshot_normalizes_duplicate_macs():
    snapshot = SnapshotIn(
        devices=[
            {"mac_address": "AA:BB:CC:DD:EE:FF", "ip_address": "192.168.1.10"},
            {"mac_address": "aa-bb-cc-dd-ee-ff", "ip_address": "192.168.1.10"},
        ]
    )

    assert len(snapshot.unique_devices()) == 1
