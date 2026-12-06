"""Record a charge using the bank status map."""

from mintlane.bank import capture
from mintlane.status import charge_status


class ChargeService:
    def create(self, amount: int, latency_seconds: float = 0.4) -> dict:
        captured = capture(amount, latency_seconds=latency_seconds)
        return {
            "id": "ch_1",
            "amount": amount,
            "status": charge_status(captured["status"]),
        }
