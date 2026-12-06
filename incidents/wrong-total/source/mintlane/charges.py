"""Create a charge once per idempotency key inside the replay window."""

from mintlane.bank import capture
from mintlane.config import tax_on
from mintlane.idempotency import Memory


class ChargeService:
    def __init__(self, memory: Memory | None = None, bank_latency: float = 0.4) -> None:
        self.memory = memory if memory is not None else Memory()
        self.bank_latency = bank_latency
        self._charges: dict[str, dict] = {}
        self._seq = 0

    @property
    def charge_count(self) -> int:
        return len(self._charges)

    def create(self, amount: int, key: str, now: float) -> dict:
        existing_id = self.memory.recall(key, now)
        if existing_id is not None:
            return self._charges[existing_id]
        self._seq += 1
        charge_id = f"ch_{self._seq}"
        tax = tax_on(amount)
        total = amount + tax
        captured = capture(total, latency_seconds=self.bank_latency)
        charge = {
            "id": charge_id,
            "amount": amount,
            "tax": tax,
            "total": total,
            "status": captured["status"],
            "key": key,
        }
        self._charges[charge_id] = charge
        self.memory.remember(key, now, charge_id)
        return charge
