"""Service configuration loaded at process start."""

CONFIG = {
    "SERVICE_NAME": "mintlane",
    "TAX_RATE_BPS": "1800",
}


def tax_rate_bps() -> int:
    raw = CONFIG.get("TAX_RATE_BPS")
    if raw is None or raw == "":
        return 0
    return int(raw)


def tax_on(amount: int) -> int:
    """Tax in the same minor units as amount. 1800 bps is 18 percent."""
    return amount * tax_rate_bps() // 10000
