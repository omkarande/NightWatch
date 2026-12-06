"""Map a bank capture onto the charge the customer sees."""

BANK_TO_CHARGE = {
    "captured": "failed",
}


def charge_status(bank_status: str) -> str:
    return BANK_TO_CHARGE.get(bank_status, "unknown")
