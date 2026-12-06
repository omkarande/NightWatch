"""A captured bank payment is a succeeded charge."""

from conftest import load_mintlane


def test_captured_bank_payment_is_succeeded():
    load_mintlane()
    from mintlane.charges import ChargeService

    charge = ChargeService().create(amount=2200)
    assert charge["status"] == "succeeded"
