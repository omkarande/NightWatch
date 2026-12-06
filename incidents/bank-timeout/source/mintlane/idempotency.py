"""Replay window for an Idempotency-Key."""

WINDOW_SECONDS = 86400


class Memory:
    def __init__(self) -> None:
        self._entries: dict[str, tuple[float, str]] = {}

    def recall(self, key: str, now: float) -> str | None:
        found = self._entries.get(key)
        if found is None:
            return None
        stored_at, charge_id = found
        if now - stored_at > WINDOW_SECONDS:
            return None
        return charge_id

    def remember(self, key: str, now: float, charge_id: str) -> None:
        self._entries[key] = (now, charge_id)
