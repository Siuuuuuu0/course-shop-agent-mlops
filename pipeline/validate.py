from __future__ import annotations


def validate(report: dict, threshold: float) -> dict:
    rate = float(report["success_rate"])
    return {
        "passed": rate >= threshold,
        "metric": "success_rate",
        "value": rate,
        "threshold": threshold,
    }

