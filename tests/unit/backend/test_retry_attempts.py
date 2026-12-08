"""
Retry attempt counting for the caller layer.

The contract is: one initial attempt plus max_retries retries, so
max_retries=0 still sends the request exactly once and never retries.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import BaseModel

from olostep.backend.api_endpoints import EndpointContract
from olostep.backend.caller import EndpointCaller
from olostep.errors import OlostepServerError_TemporaryIssue
from olostep.retry_strategy import RetryStrategy


class _TestResponse(BaseModel):
    ok: bool


def _make_caller(max_retries: int) -> EndpointCaller:
    transport = AsyncMock()
    transport.max_duration = MagicMock(return_value=0.0)
    return EndpointCaller(
        transport=transport,
        base_url="https://api.test.com",
        api_key="test_key",
        # initial_delay=0 keeps the retry sleeps at zero so the tests run fast.
        retry_strategy=RetryStrategy(max_retries=max_retries, initial_delay=0.0),
    )


def _contract() -> EndpointContract:
    return EndpointContract(
        key=("test", "retry"),
        name="Retry Test Endpoint",
        description="Endpoint used to count retry attempts",
        method="GET",
        path="/retry-test",
        response_model=_TestResponse,
    )


@pytest.mark.unit
class TestRetryAttemptCounts:
    """invoke() makes 1 + max_retries attempts for retryable errors."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("max_retries", [0, 1, 5])
    async def test_failing_call_makes_one_initial_attempt_plus_retries(
        self, max_retries: int
    ) -> None:
        caller = _make_caller(max_retries)
        caller._invoke = AsyncMock(side_effect=OlostepServerError_TemporaryIssue())

        with pytest.raises(OlostepServerError_TemporaryIssue):
            await caller.invoke(_contract())

        assert caller._invoke.await_count == max_retries + 1

    @pytest.mark.asyncio
    async def test_max_retries_zero_still_sends_the_request(self) -> None:
        """Regression: max_retries=0 used to skip the request entirely."""
        caller = _make_caller(0)
        expected = _TestResponse(ok=True)
        caller._invoke = AsyncMock(return_value=expected)

        result = await caller.invoke(_contract())

        assert result is expected
        assert caller._invoke.await_count == 1

    @pytest.mark.asyncio
    async def test_success_after_retry_returns_result(self) -> None:
        caller = _make_caller(1)
        expected = _TestResponse(ok=True)
        caller._invoke = AsyncMock(
            side_effect=[OlostepServerError_TemporaryIssue(), expected]
        )

        result = await caller.invoke(_contract())

        assert result is expected
        assert caller._invoke.await_count == 2
