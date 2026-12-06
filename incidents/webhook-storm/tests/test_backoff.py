"""Retries wait longer each time so they do not overflow the worker pool."""

from conftest import load_mintlane


def test_backoff_keeps_retries_inside_the_pool():
    load_mintlane()
    from mintlane import webhooks

    attempts = list(range(1, 9))
    delays = [webhooks.retry_delay(attempt) for attempt in attempts]
    assert delays == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 64.0, 128.0]
    result = webhooks.dispatch(attempts)
    assert result["rejected"] == 0
    assert result["peak_in_flight"] <= webhooks.POOL_SIZE
