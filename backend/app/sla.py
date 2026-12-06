from collections import defaultdict


def monthly_sla(measurements: list[dict], target_percent: float) -> list[dict]:
    buckets: dict[str, list[bool]] = defaultdict(list)
    for measurement in measurements:
        month = measurement["measured_at"].strftime("%Y-%m")
        buckets[month].append(bool(measurement["internet_reachable"]))

    result = []
    for month in sorted(buckets, reverse=True):
        samples = buckets[month]
        availability = round(sum(samples) / len(samples) * 100, 2)
        result.append(
            {
                "month": month,
                "samples": len(samples),
                "availability_percent": availability,
                "target_percent": target_percent,
                "compliant": availability >= target_percent,
            }
        )
    return result
