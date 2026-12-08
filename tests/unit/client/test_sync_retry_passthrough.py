"""
The sync client wraps state-object methods (jobs) and iterators by creating a
fresh AsyncOlostep per call. That fresh client must use the retry strategy the
user configured on the sync client, not the default one.

Regression: the fresh clients were created without retry_strategy, so sync
jobs and iterators silently ignored the configured retries.
"""

from __future__ import annotations

import pytest

from olostep.clients.sync_client import Olostep, _SyncStateProxy
from olostep.retry_strategy import RetryStrategy
from tests.stubs.fake_transport import FakeTransportSmart


class _CallerProbeState:
    """Minimal stand-in for an olostep state object.

    Its async method reports which caller was active while it ran, so the test
    can inspect the retry strategy of the fresh client built by the proxy.
    """

    def __init__(self) -> None:
        self._caller = None

    async def report_active_caller(self):
        return self._caller

    async def report_active_caller_per_item(self):
        yield self._caller


@pytest.mark.unit
class TestSyncRetryPassthrough:
    @pytest.mark.parametrize("max_retries", [0, 1, 5])
    def test_sync_job_methods_use_the_configured_retry_strategy(
        self, max_retries: int
    ) -> None:
        strategy = RetryStrategy(max_retries=max_retries, initial_delay=0.0)
        sync_client = Olostep(
            api_key="test_key",
            retry_strategy=strategy,
            _transport=FakeTransportSmart(),
        )
        proxy = _SyncStateProxy(_CallerProbeState(), sync_client)

        active_caller = proxy.report_active_caller()

        assert active_caller is not None
        assert active_caller._retry_strategy is strategy

    @pytest.mark.parametrize("max_retries", [0, 1, 5])
    def test_sync_iterators_use_the_configured_retry_strategy(
        self, max_retries: int
    ) -> None:
        strategy = RetryStrategy(max_retries=max_retries, initial_delay=0.0)
        sync_client = Olostep(
            api_key="test_key",
            retry_strategy=strategy,
            _transport=FakeTransportSmart(),
        )
        proxy = _SyncStateProxy(_CallerProbeState(), sync_client)

        callers = list(proxy.report_active_caller_per_item())

        assert len(callers) == 1
        assert callers[0] is not None
        assert callers[0]._retry_strategy is strategy
