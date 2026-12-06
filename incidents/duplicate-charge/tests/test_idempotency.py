"""A retry inside the same day must return the original charge."""

from conftest import load_mintlane


def test_replay_within_a_day_returns_the_original_charge():
    load_mintlane()
    from mintlane.charges import ChargeService

    service = ChargeService()
    first = service.create(amount=1500, key="pay_8f2", now=1_700_000_000.0)
    second = service.create(amount=1500, key="pay_8f2", now=1_700_000_060.0)
    assert second["id"] == first["id"]
    assert service.charge_count == 1
