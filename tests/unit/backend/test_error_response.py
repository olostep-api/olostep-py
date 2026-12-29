"""Tests for unified ErrorResponse parsing and 409/410/422/429 handling."""

import json
from typing import Any

import pytest
from pydantic import BaseModel

from olostep import (
    ErrorResponse,
    OlostepServerError_Conflict,
    OlostepServerError_RateLimitExceeded,
    OlostepServerError_ResourceGone,
    OlostepServerError_UnprocessableEntity,
)
from olostep.backend.api_endpoints import EndpointContract
from olostep.backend.caller import EndpointCaller
from olostep.backend.transport_protocol import RawAPIRequest, RawAPIResponse
from olostep.errors import (
    OlostepServerError_CreditsExhausted,
    OlostepServerError_InvalidEndpointCalled,
    OlostepServerError_TemporaryIssue,
)
from olostep.retry_strategy import RetryStrategy

API_KEY = "olostep_test_key_abcdefghijklmnop1234"
BASE_URL = "https://api.olostep.com/v1"


class _DummyResponse(BaseModel):
    id: str


class _SequenceTransport:
    def __init__(self, responses: list[RawAPIResponse]) -> None:
        self._responses = list(responses)
        self.calls: list[RawAPIRequest] = []

    async def request(self, request: RawAPIRequest) -> RawAPIResponse:
        self.calls.append(request)
        if len(self._responses) > 1:
            return self._responses.pop(0)
        return self._responses[0]

    async def close(self) -> None:
        return None


def _make_contract() -> EndpointContract:
    return EndpointContract(
        key=("scrapes", "create"),
        name="scrapes_create",
        description="Create a scrape",
        path="/scrapes",
        method="POST",
        response_model=_DummyResponse,
    )


def _make_caller(
    responses: list[RawAPIResponse], *, max_retries: int = 3
) -> tuple[EndpointCaller, _SequenceTransport]:
    transport = _SequenceTransport(responses)
    caller = EndpointCaller(
        transport=transport,
        base_url=BASE_URL,
        api_key=API_KEY,
        retry_strategy=RetryStrategy(max_retries=max_retries, initial_delay=0.001),
    )
    return caller, transport


def _json_response(
    status_code: int, body: dict[str, Any], headers: dict[str, str] | None = None
) -> RawAPIResponse:
    return RawAPIResponse(
        status_code=status_code,
        headers=headers or {},
        body=json.dumps(body),
    )


class TestErrorResponseMapping:
    @pytest.mark.asyncio
    async def test_402_credits_exhausted_code_and_envelope(self) -> None:
        payload = {
            "object": "error",
            "id": "err_402",
            "code": "credits_exhausted",
            "type": "billing_error",
            "status": 402,
            "title": "Credits exhausted",
            "detail": "Upgrade your plan to continue.",
        }
        caller, transport = _make_caller([_json_response(402, payload)])

        with pytest.raises(OlostepServerError_CreditsExhausted) as exc_info:
            await caller.invoke(_make_contract(), body_params={"url": "https://example.com"}, validate_request=False)

        err = exc_info.value
        assert isinstance(err.error_response, ErrorResponse)
        assert err.code == "credits_exhausted"
        assert err.error_id == "err_402"
        assert err.status_code == 402
        assert err.detail == "Upgrade your plan to continue."
        assert len(transport.calls) == 1

    @pytest.mark.asyncio
    async def test_404_route_not_found_code(self) -> None:
        payload = {
            "object": "error",
            "id": "err_404",
            "code": "route_not_found",
            "type": "invalid_request_error",
            "status": 404,
            "title": "Not found",
        }
        caller, transport = _make_caller([_json_response(404, payload)])

        with pytest.raises(OlostepServerError_InvalidEndpointCalled) as exc_info:
            await caller.invoke(_make_contract(), body_params={"url": "https://example.com"}, validate_request=False)

        assert exc_info.value.code == "route_not_found"
        assert len(transport.calls) == 1

    @pytest.mark.asyncio
    async def test_409_conflict_is_not_retried(self) -> None:
        payload = {
            "object": "error",
            "id": "err_409",
            "code": "idempotency_conflict",
            "type": "conflict_error",
            "status": 409,
            "title": "Idempotency conflict",
            "detail": "A request with this Idempotency-Key is still in flight.",
        }
        caller, transport = _make_caller([_json_response(409, payload)])

        with pytest.raises(OlostepServerError_Conflict) as exc_info:
            await caller.invoke(_make_contract(), body_params={"url": "https://example.com"}, validate_request=False)

        err = exc_info.value
        assert err.code == "idempotency_conflict"
        assert err.status_code == 409
        assert err.error_id == "err_409"
        assert len(transport.calls) == 1

    @pytest.mark.asyncio
    async def test_410_gone_is_not_retried(self) -> None:
        payload = {
            "object": "error",
            "id": "err_410",
            "code": "resource_expired",
            "type": "invalid_request_error",
            "status": 410,
            "title": "Resource expired",
            "detail": "This scrape result has expired.",
        }
        caller, transport = _make_caller([_json_response(410, payload)])

        with pytest.raises(OlostepServerError_ResourceGone) as exc_info:
            await caller.invoke(_make_contract(), body_params={"url": "https://example.com"}, validate_request=False)

        assert exc_info.value.code == "resource_expired"
        assert exc_info.value.status_code == 410
        assert len(transport.calls) == 1

    @pytest.mark.asyncio
    async def test_422_unprocessable_entity_with_field_errors_is_not_retried(self) -> None:
        payload = {
            "object": "error",
            "id": "err_422",
            "code": "idempotency_key_reuse",
            "type": "validation_error",
            "status": 422,
            "title": "Idempotency key reused",
            "detail": "The key was already used with a different request payload.",
            "errors": [{"field": "url", "message": "must match original request"}],
        }
        caller, transport = _make_caller([_json_response(422, payload)])

        with pytest.raises(OlostepServerError_UnprocessableEntity) as exc_info:
            await caller.invoke(_make_contract(), body_params={"url": "https://example.com"}, validate_request=False)

        err = exc_info.value
        assert err.code == "idempotency_key_reuse"
        assert err.error_response is not None
        assert err.error_response.errors is not None
        assert err.error_response.errors[0].field == "url"
        assert len(transport.calls) == 1

    @pytest.mark.asyncio
    async def test_429_rate_limit_retries_and_exposes_retry_after(self) -> None:
        payload = {
            "object": "error",
            "id": "err_429",
            "code": "rate_limit_exceeded",
            "type": "rate_limit_error",
            "status": 429,
            "title": "Rate limit exceeded",
            "detail": "Too many requests.",
            "retry_after": 0.005,
        }
        caller, transport = _make_caller(
            [_json_response(429, payload, headers={"Retry-After": "0.005"})],
            max_retries=2,
        )

        with pytest.raises(OlostepServerError_RateLimitExceeded) as exc_info:
            await caller.invoke(_make_contract(), body_params={"url": "https://example.com"}, validate_request=False)

        err = exc_info.value
        assert isinstance(err, OlostepServerError_TemporaryIssue)
        assert err.code == "rate_limit_exceeded"
        assert err.retry_after == 0.005
        assert len(transport.calls) == 2

    @pytest.mark.asyncio
    async def test_429_recovers_on_retry_with_header_only_retry_after(self) -> None:
        responses = [
            _json_response(429, {"message": "slow down"}, headers={"Retry-After": "0.005"}),
            _json_response(200, {"id": "scrape_ok"}),
        ]
        caller, transport = _make_caller(responses, max_retries=3)

        result = await caller.invoke(
            _make_contract(),
            body_params={"url": "https://example.com"},
            validate_request=False,
        )

        assert result.id == "scrape_ok"
        assert len(transport.calls) == 2

    @pytest.mark.asyncio
    async def test_429_invalid_retry_after_falls_back_to_backoff(self) -> None:
        for bad_value in ("nan", -5, "-inf"):
            payload = {
                "object": "error",
                "id": "err_429_bad",
                "code": "rate_limit_exceeded",
                "status": 429,
                "title": "Rate limit exceeded",
                "retry_after": bad_value,
            }
            caller, transport = _make_caller([_json_response(429, payload)], max_retries=2)
            with pytest.raises(OlostepServerError_RateLimitExceeded) as exc_info:
                await caller.invoke(
                    _make_contract(),
                    body_params={"url": "https://example.com"},
                    validate_request=False,
                )
            assert exc_info.value.retry_after is None
            assert len(transport.calls) == 2

    @pytest.mark.asyncio
    async def test_non_object_json_body_and_legacy_status_code(self) -> None:
        for status, raw_body, exc_type in (
            (409, "[1, 2]", OlostepServerError_Conflict),
            (429, '"Too Many Requests"', OlostepServerError_RateLimitExceeded),
        ):
            caller, _ = _make_caller(
                [RawAPIResponse(status_code=status, headers={}, body=raw_body)],
                max_retries=1,
            )
            with pytest.raises(exc_type) as exc_info:
                await caller.invoke(
                    _make_contract(),
                    body_params={"url": "https://example.com"},
                    validate_request=False,
                )
            assert exc_info.value.status_code == status

    def test_pydantic_validation_error_not_exported_at_top_level(self) -> None:
        import olostep

        assert "ValidationError" not in olostep.__all__
        assert not hasattr(olostep, "ValidationError")

