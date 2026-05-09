"""Shared validation benchmarks for weekend B2C presell tests."""

WEEKEND_VALIDATION_BENCHMARK = {
    "name": "Weekend presell benchmark",
    "spend": "GBP 300-500",
    "traffic": "500-1,500 targeted visitors",
    "fail": "fewer than 5 paid buyers",
    "pass": "10-20 paid buyers",
    "strong_pass": "25+ paid buyers",
}


def weekend_validation_benchmark() -> dict:
    """Return a copy of the standard weekend validation benchmark."""
    return dict(WEEKEND_VALIDATION_BENCHMARK)
