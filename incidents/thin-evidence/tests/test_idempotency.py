"""A retry inside the same day must return the original charge."""

from conftest import load_mintlane


def test_replay_within_a_day_returns_the_original_charge():
    load_mintlane()
    from mintlane.idempotency import Memory

    memory = Memory()
    memory.remember("pay_8f2", 1_700_000_000.0, "ch_1")
    assert memory.recall("pay_8f2", 1_700_000_060.0) == "ch_1"
