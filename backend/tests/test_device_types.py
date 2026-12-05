from app.device_types import TYPE_LABELS, classify_device


def test_gateway_ip_is_classified_as_router():
    result = classify_device("f8:b1:32:7e:f3:d1", "192.168.18.1", None)
    assert result.device_type == "router"


def test_vendor_prefix_resolves_manufacturer_and_type():
    result = classify_device("00:15:5d:9d:b2:39", "172.23.181.20", None)
    assert result.manufacturer == "Microsoft (Hyper-V)"
    assert result.device_type == "virtual"


def test_hostname_overrides_vendor_hint():
    result = classify_device("24:b2:b9:1e:e9:e1", "192.168.18.17", "Galaxy-S23")
    assert result.device_type == "phone"


def test_unknown_mac_falls_back_to_unknown_with_label():
    result = classify_device("de:ad:be:ef:00:01", "192.168.1.50", None)
    assert result.device_type == "unknown"
    assert TYPE_LABELS[result.device_type] == "Desconocido"
