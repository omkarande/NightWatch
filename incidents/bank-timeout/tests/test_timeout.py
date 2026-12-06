"""A capture that takes about a second is inside the client's wait."""

from conftest import load_mintlane


def test_capture_accepts_normal_bank_latency():
    load_mintlane()
    from mintlane.bank import capture

    result = capture(5000, latency_seconds=1.0)
    assert result["status"] == "captured"
