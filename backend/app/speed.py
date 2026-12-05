def mbps_from_bytes(byte_count: int, seconds: float) -> float:
    if seconds <= 0:
        return 0.0
    return round((byte_count * 8) / seconds / 1_000_000, 2)
