"""Process health probe. A slow probe is noisy and is not the charge outage."""

HEALTH_TIMEOUT_SECONDS = 0.2


def probe(latency_seconds: float) -> str:
    if latency_seconds > HEALTH_TIMEOUT_SECONDS:
        return "timeout"
    return "ok"
