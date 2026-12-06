import csv
import io
from pathlib import Path

DEFAULT_OUI_FILE = Path(__file__).resolve().parent / "data" / "oui.csv"


def is_randomized_mac(mac_address: str) -> bool:
    first_octet = int(mac_address.split(":")[0], 16)
    return bool(first_octet & 0b00000010)


def load_oui_csv(content: str) -> dict[str, str]:
    table: dict[str, str] = {}
    reader = csv.reader(io.StringIO(content))
    for row in reader:
        if not row or row[0].lstrip().startswith("#") or len(row) < 2:
            continue
        prefix = row[0].strip().replace(":", "").replace("-", "").upper()
        if len(prefix) == 6:
            table[prefix] = row[1].strip()
    return table


def load_default_table() -> dict[str, str]:
    if not DEFAULT_OUI_FILE.exists():
        return {}
    return load_oui_csv(DEFAULT_OUI_FILE.read_text(encoding="utf-8"))


def lookup_vendor(mac_address: str, table: dict[str, str]) -> str | None:
    prefix = mac_address.replace(":", "").replace("-", "")[:6].upper()
    return table.get(prefix)
