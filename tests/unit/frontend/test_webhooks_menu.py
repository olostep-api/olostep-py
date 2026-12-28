"""Offline request and response checks for webhooks and metadata."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest

from olostep import (
    AsyncOlostep,
    MetadataInput,
    MetadataUpdateInput,
    MetadataValue,
    Olostep,
    SearchCategory,
    WebhookDeleteResult,
    WebhookDeliveryListResult,
    WebhookDeliveryResult,
    WebhookListResult,
    WebhookResult,
)
from olostep.backend.caller import IDEMPOTENCY_KEY_HEADER
from olostep.backend.transport_protocol import RawAPIResponse, Transport

pytestmark = pytest.mark.unit
BASE = "https://api.example.test/v1"
URL = "https://example.test/events"
HOOK = {
    "id": "webhook_1",
    "object": "webhook",
    "url": URL,
    "enabled_events": ["batch.completed"],
    "description": None,
    "metadata": {"team": "blue"},
    "status": "enabled",
    "created": 10,
    "updated": 20,
    "previous_secret_expires": None,
}
DELIVERY = {
    "id": "delivery_1",
    "object": "webhook_delivery",
    "event_id": "event_1",
    "event_type": "batch.completed",
    "webhook_id": "webhook_1",
    "resource_id": "batch_1",
    "status": "pending",
    "test": True,
    "retry_of": None,
    "attempt_count": 0,
    "next_retry": None,
    "created": 20,
    "completed": None,
}


@pytest.fixture
def transport():
    return AsyncMock(spec=Transport)


@pytest.fixture
def client(transport):
    return AsyncOlostep(_base_url=BASE, _transport=transport)


def respond(transport, payload):
    transport.request.return_value = RawAPIResponse(200, {}, json.dumps(payload))


def check(
    transport,
    method,
    path,
    *,
    body=None,
    query=None,
    idempotency_key=None,
    expect_idempotency_key=None,
):
    request = transport.request.await_args.args[0]
    assert (request.method, request.url) == (method, BASE + path)
    assert request.json == (body or {})
    assert request.query == (query or {})
    if idempotency_key is not None:
        assert request.headers == {IDEMPOTENCY_KEY_HEADER: idempotency_key}
    elif expect_idempotency_key is True:
        assert request.headers is not None
        key = request.headers.get(IDEMPOTENCY_KEY_HEADER)
        assert isinstance(key, str) and len(key) > 0
    elif expect_idempotency_key is False:
        assert request.headers is None


@pytest.mark.asyncio
async def test_manage_webhooks(client, transport):
    hooks = client.webhooks
    respond(transport, {**HOOK, "secret": "first"})
    created = await hooks.create(
        URL, enabled_events=["batch.completed"], idempotency_key="create-1"
    )
    check(
        transport,
        "POST",
        "/webhooks",
        body={"url": URL, "enabled_events": ["batch.completed"]},
        idempotency_key="create-1",
    )
    assert isinstance(created, WebhookResult)
    assert vars(created) == {**HOOK, "secret": "first"}
    assert "first" not in repr(created)

    respond(
        transport,
        {"object": "list", "items": [HOOK], "has_more": True, "cursor": "next"},
    )
    page = await hooks.list(limit=1, cursor="start")
    check(
        transport,
        "GET",
        "/webhooks",
        query={"limit": 1, "cursor": "start"},
        expect_idempotency_key=False,
    )
    assert isinstance(page, WebhookListResult)
    assert page.has_more and page.cursor == "next"
    assert isinstance(page.items[0], WebhookResult)
    assert page.items[0].secret is None

    respond(transport, HOOK)
    result = await hooks.get(created.id)
    check(transport, "GET", "/webhooks/webhook_1", expect_idempotency_key=False)
    assert result.secret is None
    changes = {"description": "", "metadata": {"team": ""}, "status": "disabled"}
    respond(transport, {**HOOK, "status": "disabled"})
    updated = await hooks.update(created.id, **changes, idempotency_key="update-1")
    check(
        transport,
        "POST",
        "/webhooks/webhook_1",
        body=changes,
        idempotency_key="update-1",
    )
    assert updated.status == "disabled"

    respond(transport, {**HOOK, "secret": "second"})
    rotated = await hooks.rotate_secret(created.id, expire_previous_after=0)
    check(
        transport,
        "POST",
        "/webhooks/webhook_1/rotate-secret",
        body={"expire_previous_after": 0},
        expect_idempotency_key=True,
    )
    assert rotated.secret == "second"
    assert "second" not in repr(rotated)
    respond(transport, HOOK)
    expired = await hooks.expire_previous_secret(
        created.id, idempotency_key="expire-1"
    )
    check(
        transport,
        "POST",
        "/webhooks/webhook_1/expire-previous-secret",
        idempotency_key="expire-1",
    )
    assert expired.previous_secret_expires is None

    respond(transport, {"id": created.id, "object": "webhook", "deleted": True})
    deleted = await hooks.delete(created.id, idempotency_key="delete-1")
    check(transport, "DELETE", "/webhooks/webhook_1", idempotency_key="delete-1")
    assert isinstance(deleted, WebhookDeleteResult)
    assert deleted.deleted and deleted.id == created.id


@pytest.mark.asyncio
async def test_delivery_summaries_and_details(client, transport):
    hooks = client.webhooks
    respond(transport, DELIVERY)
    delivery = await hooks.test(
        "webhook_1", event_type="batch.completed", idempotency_key="test-1"
    )
    check(
        transport,
        "POST",
        "/webhooks/webhook_1/test",
        body={"event_type": "batch.completed"},
        idempotency_key="test-1",
    )
    assert isinstance(delivery, WebhookDeliveryResult)
    assert delivery.test and delivery.payload is None

    respond(
        transport,
        {"object": "list", "items": [DELIVERY], "has_more": False, "cursor": None},
    )
    filters = {
        k: DELIVERY[k]
        for k in ("webhook_id", "event_type", "event_id", "resource_id", "status")
    }
    filters.update(limit=10, cursor="start")
    page = await hooks.list_deliveries(**filters, created_gte=0, created_lte=25)
    check(
        transport,
        "GET",
        "/webhooks/deliveries",
        query={**filters, "created[gte]": 0, "created[lte]": 25},
        expect_idempotency_key=False,
    )
    assert isinstance(page, WebhookDeliveryListResult)
    assert not page.has_more and page.cursor is None
    assert isinstance(page.items[0], WebhookDeliveryResult)
    assert page.items[0].id == delivery.id

    detail = {
        **DELIVERY,
        "url": URL,
        "payload": {"nested": [1]},
        "attempt_count": 1,
        "attempts": [
            {
                "attempt": 1,
                "created": 21,
                "response_code": 503,
                "duration": 12,
                "retrying_in": None,
                "error": None,
            }
        ],
    }
    respond(transport, detail)
    result = await hooks.get_delivery(delivery.id)
    check(
        transport,
        "GET",
        "/webhooks/deliveries/delivery_1",
        expect_idempotency_key=False,
    )
    assert vars(result) == detail
    respond(transport, {**DELIVERY, "id": "delivery_2", "retry_of": delivery.id})
    retry = await hooks.retry_delivery(delivery.id)
    check(
        transport,
        "POST",
        "/webhooks/deliveries/delivery_1/retry",
        expect_idempotency_key=True,
    )
    assert retry.retry_of == delivery.id


def test_sync_webhooks(transport):
    client = Olostep(_base_url=BASE, _transport=transport)
    assert "webhooks" in dir(client)
    assert "list_deliveries" in dir(client.webhooks)
    respond(
        transport, {"object": "list", "items": [], "has_more": False, "cursor": None}
    )
    assert client.webhooks.list_deliveries().items == []
    check(transport, "GET", "/webhooks/deliveries")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "resource,argument,fields",
    [
        ("scrapes", URL, {"url": URL, "retrieve_id": "r", "result": {}}),
        (
            "batches",
            [URL],
            {"status": "completed", "total_urls": 1, "completed_urls": 1},
        ),
        ("crawls", URL, {"status": "completed", "start_url": URL}),
        ("maps", URL, {"urls_count": 1, "urls": [URL]}),
        ("answers", "Find events", {"task": "Find events"}),
        ("searches", "events", {"query": "events"}),
    ],
)
async def test_metadata(client, transport, resource, argument, fields):
    menu = getattr(client, resource)
    response = {"id": "item_1", "created": 10, **fields}
    respond(transport, response)
    options = {"max_pages": 1} if resource == "crawls" else {}
    await menu.create(argument, **options)
    assert "metadata" not in transport.request.await_args.args[0].json

    metadata = {"team": "blue", "priority": 2, "urgent": False}
    stored = {"team": "blue", "priority": "2", "urgent": "false"}
    respond(transport, {**response, "metadata": stored})
    created = await menu.create(argument, metadata=metadata, **options)
    assert transport.request.await_args.args[0].json["metadata"] == metadata
    assert created.metadata == stored

    patch = {"priority": "", "team": "red"}
    respond(transport, {**response, "metadata": {"team": "red", "urgent": "false"}})
    updated = await menu.update_metadata(created.id, patch)
    check(transport, "POST", f"/{resource}/item_1", body={"metadata": patch})
    assert updated.id == created.id
    assert updated.metadata == {"team": "red", "urgent": "false"}


@pytest.mark.asyncio
async def test_map_update_pagination(client, transport):
    page = {"id": "map_1", "urls": [URL], "urls_count": 1, "cursor": "next"}
    respond(transport, {**page, "url": URL})
    updated = await client.maps.update_metadata("map_1", {})
    check(transport, "POST", "/maps/map_1", body={"metadata": {}})
    respond(transport, {"urls": [], "urls_count": 0})
    assert [url async for url in updated.urls()] == [URL]
    check(transport, "POST", "/maps", body={"url": URL, "cursor": "next"})

    respond(transport, page)
    updated = await client.maps.update_metadata("map_1", {})
    with pytest.raises(ValueError, match="omitted the map URL"):
        async for _ in updated.urls():
            pass


@pytest.mark.asyncio
async def test_webhook_update_clears_nullable_fields_and_encodes_paths(client, transport):
    respond(transport, {**HOOK, "description": None, "metadata": {}})
    await client.webhooks.update("webhook_1", description=None, metadata=None)
    check(
        transport,
        "POST",
        "/webhooks/webhook_1",
        body={"description": None, "metadata": None},
    )

    respond(transport, HOOK)
    await client.webhooks.get("x/../../batches/b1?y=1")
    check(transport, "GET", "/webhooks/x%2F..%2F..%2Fbatches%2Fb1%3Fy%3D1")

    respond(transport, {"id": "scrape_1", "created": 10, "url": URL, "retrieve_id": "r", "result": {}, "metadata": {}})
    await client.scrapes.update_metadata("s/1", None)
    check(transport, "POST", "/scrapes/s%2F1", body={"metadata": None})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "resource,argument,fields",
    [
        ("scrapes", URL, {"url": URL, "retrieve_id": "r", "result": {}}),
        (
            "batches",
            [URL],
            {"status": "completed", "total_urls": 1, "completed_urls": 1},
        ),
        ("crawls", URL, {"status": "completed", "start_url": URL}),
        ("maps", URL, {"urls_count": 1, "urls": [URL]}),
        ("answers", "Find events", {"task": "Find events"}),
        ("searches", "events", {"query": "events"}),
    ],
)
async def test_create_accepts_empty_string_metadata(
    client, transport, resource, argument, fields
):
    menu = getattr(client, resource)
    respond(transport, {"id": "item_1", "created": 10, **fields, "metadata": {}})
    options = {"max_pages": 1} if resource == "crawls" else {}
    await menu.create(argument, metadata="", **options)
    assert transport.request.await_args.args[0].json["metadata"] == ""


@pytest.mark.asyncio
async def test_search_category_and_public_exports(client, transport):
    assert MetadataValue is not None
    assert MetadataInput is not None
    assert MetadataUpdateInput is not None
    category: SearchCategory = {"type": "people", "parameters": {"name": "Ada"}}
    respond(
        transport,
        {
            "id": "search_1",
            "created": 10,
            "query": "",
            "metadata": {"team": "blue"},
            "result": {"people": [{"name": "Ada"}], "parameters": {"name": "Ada"}},
        },
    )
    result = await client.searches.create(category=category, metadata={"team": "blue"})
    check(
        transport,
        "POST",
        "/searches",
        body={"category": category, "metadata": {"team": "blue"}},
        expect_idempotency_key=False,
    )
    assert result.people == [{"name": "Ada"}]
    assert result.parameters == {"name": "Ada"}

