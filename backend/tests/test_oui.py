from app.oui import is_randomized_mac, load_oui_csv, lookup_vendor


def test_locally_administered_bit_marks_randomized_mac():
    assert is_randomized_mac("66:16:65:48:30:64") is True
    assert is_randomized_mac("f8:b1:32:7e:f3:d1") is False


def test_csv_database_resolves_vendor_and_ignores_comments():
    table = load_oui_csv("# comentario\nAABBCC,Acme Corp\n001122,Otra Marca\n")
    assert lookup_vendor("aa:bb:cc:dd:ee:01", table) == "Acme Corp"
    assert lookup_vendor("00:11:22:33:44:55", table) == "Otra Marca"


def test_unknown_vendor_returns_none():
    assert lookup_vendor("de:ad:be:ef:00:01", {}) is None
