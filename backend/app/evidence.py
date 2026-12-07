from statistics import median as _median


def median(values: list[float]) -> float | None:
    return round(_median(values), 2) if values else None


def _percent_of(value: float | None, reference: float | None) -> float | None:
    if value is None or not reference:
        return None
    return round(value / reference * 100, 1)


def summarize_evidence(
    reachability: list[bool],
    download_samples: list[float],
    upload_samples: list[float],
    contracted_download: float | None,
    contracted_upload: float | None,
    promised_availability: float | None,
) -> dict:
    actual = round(sum(reachability) / len(reachability) * 100, 2) if reachability else None
    compliant = None if actual is None or promised_availability is None else actual >= promised_availability
    median_download = median(download_samples)
    median_upload = median(upload_samples)
    return {
        "availability": {"actual_percent": actual, "promised_percent": promised_availability, "compliant": compliant, "samples": len(reachability)},
        "speed": {
            "median_download_mbps": median_download,
            "download_percent_of_contract": _percent_of(median_download, contracted_download),
            "median_upload_mbps": median_upload,
            "upload_percent_of_contract": _percent_of(median_upload, contracted_upload),
            "samples": len(download_samples),
        },
    }
