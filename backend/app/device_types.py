from dataclasses import dataclass

from .oui import is_randomized_mac, load_default_table, lookup_vendor

GATEWAY_IPS_SUFFIX = (".1",)
_OUI_TABLE = load_default_table()

OUI_VENDORS: dict[str, str] = {
    "00:15:5d": "Microsoft (Hyper-V)",
    "00:1a:11": "Google",
    "24:b2:b9": "Tuya / IoT",
    "66:16:65": "Dispositivo privado (MAC aleatoria)",
    "f8:b1:32": "Fabricante no identificado",
    "b8:27:eb": "Raspberry Pi",
    "dc:a6:32": "Raspberry Pi",
    "00:50:56": "VMware",
    "08:00:27": "VirtualBox",
    "3c:22:fb": "Apple",
    "f0:18:98": "Apple",
    "ac:bc:32": "Apple",
    "28:cf:e9": "Apple",
    "00:e0:4c": "Realtek",
    "b0:be:76": "TP-Link",
    "50:c7:bf": "TP-Link",
    "ec:08:6b": "TP-Link",
    "00:1d:0f": "TP-Link",
    "44:d9:e7": "Ubiquiti",
    "dc:9f:db": "Ubiquiti",
    "00:1b:63": "Apple",
    "14:91:82": "Samsung",
    "30:07:4d": "Samsung",
    "a4:cf:12": "Espressif (IoT)",
    "24:0a:c4": "Espressif (IoT)",
}

TYPE_LABELS = {
    "router": "Router / Gateway",
    "computer": "Computadora",
    "phone": "Teléfono",
    "iot": "Dispositivo IoT",
    "printer": "Impresora",
    "virtual": "Máquina virtual",
    "unknown": "Desconocido",
}

VENDOR_TYPE_HINTS: dict[str, str] = {
    "Microsoft (Hyper-V)": "virtual",
    "VMware": "virtual",
    "VirtualBox": "virtual",
    "Raspberry Pi": "computer",
    "Tuya / IoT": "iot",
    "Espressif (IoT)": "iot",
    "TP-Link": "router",
    "Ubiquiti": "router",
    "Apple": "phone",
    "Samsung": "phone",
    "Google": "phone",
}


@dataclass(frozen=True)
class DeviceClassification:
    manufacturer: str | None
    device_type: str
    randomized_mac: bool = False


def classify_device(mac_address: str, ip_address: str | None, hostname: str | None) -> DeviceClassification:
    prefix = mac_address[:8].lower()
    randomized = is_randomized_mac(mac_address)
    manufacturer = lookup_vendor(mac_address, _OUI_TABLE) or (None if randomized else OUI_VENDORS.get(prefix))
    device_type = VENDOR_TYPE_HINTS.get(manufacturer or "", "unknown")
    if ip_address and ip_address.endswith(GATEWAY_IPS_SUFFIX):
        device_type = "router"
    name = (hostname or "").lower()
    if any(token in name for token in ("printer", "print", "hp", "epson", "canon")):
        device_type = "printer"
    elif any(token in name for token in ("iphone", "android", "phone", "pixel", "galaxy")):
        device_type = "phone"
    elif any(token in name for token in ("laptop", "desktop", "pc", "macbook", "win")):
        device_type = "computer"
    return DeviceClassification(manufacturer=manufacturer, device_type=device_type, randomized_mac=randomized)
