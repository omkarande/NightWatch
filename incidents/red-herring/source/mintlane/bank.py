"""Outbound client for the acquiring bank."""


class BankTimeout(Exception):
    """The bank did not answer before the client gave up."""


TIMEOUT_SECONDS = 3.0


def capture(amount: int, latency_seconds: float) -> dict:
    if latency_seconds > TIMEOUT_SECONDS:
        raise BankTimeout(f"bank client timeout after {TIMEOUT_SECONDS}s")
    return {"status": "captured", "amount": amount}
