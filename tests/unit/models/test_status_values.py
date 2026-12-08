"""
Job status parsing must never break on a failed job or on a status value the
SDK does not know yet. Known values become enum members; unknown values are
kept as plain text.

Regression: batch create, batch info and crawl pages accepted only
"in_progress" and "completed", so a failed job raised a validation error
instead of returning the job.
"""

from __future__ import annotations

import pytest

from olostep.clients.async_client import AsyncOlostep
from olostep.models.response import (
    BatchCreateResponse,
    BatchInfoResponse,
    CrawlPagesResponse,
    Status,
)
from tests.stubs.fake_transport import FakeTransportSmart

BATCH_CREATE_BODY = {
    "id": "batch_123",
    "object": "batch",
    "status": "failed",
    "created": 1793791655,
    "total_urls": 1,
    "completed_urls": 0,
    "start_date": "2026-11-06",
}

BATCH_INFO_BODY = {
    "id": "batch_123",
    "object": "batch",
    "status": "failed",
    "created": 1793791655,
    "total_urls": 1,
    "completed_urls": 0,
    "number_retried": 0,
    "start_date": "2026-11-06",
}

CRAWL_PAGES_BODY = {
    "id": "crawl_123",
    "object": "crawl",
    "status": "failed",
    "pages_count": 0,
    "pages": [],
    "metadata": {"external_urls": [], "failed_urls": ["https://example.com"]},
    "cursor": None,
}


@pytest.mark.unit
class TestStatusParsing:
    def test_batch_create_accepts_failed(self) -> None:
        response = BatchCreateResponse(**BATCH_CREATE_BODY)
        assert response.status is Status.FAILED
        assert str(response.status) == "failed"

    def test_batch_info_accepts_failed(self) -> None:
        response = BatchInfoResponse(**BATCH_INFO_BODY)
        assert response.status is Status.FAILED

    def test_crawl_pages_accepts_failed(self) -> None:
        response = CrawlPagesResponse(**CRAWL_PAGES_BODY)
        assert response.status is Status.FAILED

    @pytest.mark.parametrize(
        "model, body",
        [
            (BatchCreateResponse, BATCH_CREATE_BODY),
            (BatchInfoResponse, BATCH_INFO_BODY),
            (CrawlPagesResponse, CRAWL_PAGES_BODY),
        ],
    )
    def test_unknown_status_is_kept_as_text(self, model, body) -> None:
        response = model(**{**body, "status": "paused_for_review"})
        assert response.status == "paused_for_review"
        assert isinstance(response.status, str)

    def test_known_status_still_becomes_enum(self) -> None:
        response = BatchInfoResponse(**{**BATCH_INFO_BODY, "status": "completed"})
        assert response.status is Status.COMPLETED


@pytest.mark.unit
class TestFailedStatusThroughPublicMethods:
    """A failed job reaches the user as a result, not as a validation error."""

    @pytest.mark.asyncio
    async def test_batch_info_returns_failed_batch(self) -> None:
        transport = FakeTransportSmart(
            overrides={("GET", "/v1/batches/batch_123"): BATCH_INFO_BODY}
        )
        async with AsyncOlostep(_transport=transport) as client:
            info = await client.batches.info("batch_123")

        assert str(info.status) == "failed"

    @pytest.mark.asyncio
    async def test_batch_create_returns_failed_batch(self) -> None:
        transport = FakeTransportSmart(
            overrides={("POST", "/v1/batches"): BATCH_CREATE_BODY}
        )
        async with AsyncOlostep(_transport=transport) as client:
            batch = await client.batches.create(["https://example.com"])

        assert str(batch.status) == "failed"

    @pytest.mark.asyncio
    async def test_batch_info_returns_unknown_status_as_text(self) -> None:
        transport = FakeTransportSmart(
            overrides={
                ("GET", "/v1/batches/batch_123"): {
                    **BATCH_INFO_BODY,
                    "status": "paused_for_review",
                }
            }
        )
        async with AsyncOlostep(_transport=transport) as client:
            info = await client.batches.info("batch_123")

        assert str(info.status) == "paused_for_review"
