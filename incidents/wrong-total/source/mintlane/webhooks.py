"""Deliver merchant webhooks with backoff inside a fixed worker pool."""

POOL_SIZE = 4


def retry_delay(attempt: int) -> float:
    """Seconds before retry `attempt` (1-based)."""
    if attempt < 1:
        raise ValueError("attempt starts at 1")
    return float(2 ** (attempt - 1))


def dispatch(attempts: list[int], pool_size: int = POOL_SIZE) -> dict:
    """Group retries that become due at the same instant and apply the pool cap."""
    buckets: dict[float, int] = {}
    for attempt in attempts:
        due = retry_delay(attempt)
        buckets[due] = buckets.get(due, 0) + 1
    rejected = 0
    peak = 0
    for count in buckets.values():
        peak = max(peak, count)
        if count > pool_size:
            rejected += count - pool_size
    return {"peak_in_flight": peak, "rejected": rejected}
