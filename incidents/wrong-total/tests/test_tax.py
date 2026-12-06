"""Totals include 18 percent tax."""

from conftest import load_mintlane


def test_tax_is_applied_to_the_total():
    load_mintlane()
    from mintlane.config import tax_on

    amount = 10000
    assert amount + tax_on(amount) == 11800
