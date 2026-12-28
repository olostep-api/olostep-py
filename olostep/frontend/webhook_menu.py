"""Manage webhook destinations and inspect deliveries."""

from __future__ import annotations

from typing import Any, TypeAlias

from ..backend import api_endpoints as endpoints
from ..backend.caller import EndpointCaller
from ..models.common import MetadataInput, MetadataUpdateInput
from .client_state import (
    WebhookDeleteResult,
    WebhookDeliveryListResult,
    WebhookDeliveryResult,
    WebhookListResult,
    WebhookResult,
)

_EventList: TypeAlias = list[str]
_UNSET: Any = object()


def _provided(**params: Any) -> dict[str, Any]:
    return {key: value for key, value in params.items() if value is not None}


def _present(**params: Any) -> dict[str, Any]:
    return {key: value for key, value in params.items() if value is not _UNSET}


class WebhookMenu:
    """Manage webhook destinations, signing secrets, and event deliveries."""

    def __init__(self, caller: EndpointCaller) -> None:
        self._caller = caller

    async def create(
        self,
        url: str,
        *,
        enabled_events: _EventList,
        status: str | None = None,
        description: str | None = None,
        metadata: MetadataInput = None,
        idempotency_key: str | None = None,
    ) -> WebhookResult:
        """Register a destination. Use ["*"] alone to subscribe to all events."""
        data = await self._caller.invoke(
            endpoints.WEBHOOK_CREATE,
            body_params=_provided(
                url=url,
                enabled_events=enabled_events,
                status=status,
                description=description,
                metadata=metadata,
            ),
            idempotency_key=idempotency_key,
        )
        return WebhookResult(data)

    async def list(
        self, *, limit: int | None = None, cursor: str | None = None
    ) -> WebhookListResult:
        """List webhook destinations using an optional pagination cursor."""
        data = await self._caller.invoke(
            endpoints.WEBHOOK_LIST, query_params=_provided(limit=limit, cursor=cursor)
        )
        return WebhookListResult(data)

    async def get(self, webhook_id: str) -> WebhookResult:
        """Retrieve a destination without its signing secret."""
        data = await self._caller.invoke(
            endpoints.WEBHOOK_GET, path_params={"webhook_id": webhook_id}
        )
        return WebhookResult(data)

    async def update(
        self,
        webhook_id: str,
        *,
        url: str = _UNSET,
        enabled_events: _EventList = _UNSET,
        status: str = _UNSET,
        description: str | None = _UNSET,
        metadata: MetadataUpdateInput = _UNSET,
        idempotency_key: str | None = None,
    ) -> WebhookResult:
        """Update the supplied destination settings and merge or clear metadata.

        Pass ``description=None`` to clear the description, or ``metadata=None`` /
        ``metadata=""`` to clear all metadata keys.
        """
        data = await self._caller.invoke(
            endpoints.WEBHOOK_UPDATE,
            path_params={"webhook_id": webhook_id},
            body_params=_present(
                url=url,
                enabled_events=enabled_events,
                status=status,
                description=description,
                metadata=metadata,
            ),
            idempotency_key=idempotency_key,
        )
        return WebhookResult(data)

    async def delete(
        self, webhook_id: str, *, idempotency_key: str | None = None
    ) -> WebhookDeleteResult:
        """Delete a webhook destination."""
        data = await self._caller.invoke(
            endpoints.WEBHOOK_DELETE,
            path_params={"webhook_id": webhook_id},
            idempotency_key=idempotency_key,
        )
        return WebhookDeleteResult(data)

    async def rotate_secret(
        self,
        webhook_id: str,
        *,
        expire_previous_after: int | None = None,
        idempotency_key: str | None = None,
    ) -> WebhookResult:
        """Return a new signing secret. The previous secret expires in 0–86400 seconds."""
        data = await self._caller.invoke(
            endpoints.WEBHOOK_ROTATE_SECRET,
            path_params={"webhook_id": webhook_id},
            body_params=_provided(expire_previous_after=expire_previous_after),
            idempotency_key=idempotency_key,
        )
        return WebhookResult(data)

    async def expire_previous_secret(
        self, webhook_id: str, *, idempotency_key: str | None = None
    ) -> WebhookResult:
        """Immediately expire the previous signing secret."""
        data = await self._caller.invoke(
            endpoints.WEBHOOK_EXPIRE_PREVIOUS_SECRET,
            path_params={"webhook_id": webhook_id},
            idempotency_key=idempotency_key,
        )
        return WebhookResult(data)

    async def test(
        self,
        webhook_id: str,
        *,
        event_type: str,
        idempotency_key: str | None = None,
    ) -> WebhookDeliveryResult:
        """Send a test event and return its delivery summary."""
        data = await self._caller.invoke(
            endpoints.WEBHOOK_TEST,
            path_params={"webhook_id": webhook_id},
            body_params={"event_type": event_type},
            idempotency_key=idempotency_key,
        )
        return WebhookDeliveryResult(data)

    async def list_deliveries(
        self,
        *,
        limit: int | None = None,
        cursor: str | None = None,
        webhook_id: str | None = None,
        event_type: str | None = None,
        event_id: str | None = None,
        resource_id: str | None = None,
        status: str | None = None,
        created_gte: int | None = None,
        created_lte: int | None = None,
    ) -> WebhookDeliveryListResult:
        """Filter deliveries by event, destination, status, or inclusive Unix timestamps."""
        query = _provided(
            limit=limit,
            cursor=cursor,
            webhook_id=webhook_id,
            event_type=event_type,
            event_id=event_id,
            resource_id=resource_id,
            status=status,
        )
        if created_gte is not None:
            query["created[gte]"] = created_gte
        if created_lte is not None:
            query["created[lte]"] = created_lte
        data = await self._caller.invoke(
            endpoints.WEBHOOK_LIST_DELIVERIES, query_params=query
        )
        return WebhookDeliveryListResult(data)

    async def get_delivery(self, delivery_id: str) -> WebhookDeliveryResult:
        """Retrieve the delivery payload and attempt history."""
        data = await self._caller.invoke(
            endpoints.WEBHOOK_GET_DELIVERY, path_params={"delivery_id": delivery_id}
        )
        return WebhookDeliveryResult(data)

    async def retry_delivery(
        self, delivery_id: str, *, idempotency_key: str | None = None
    ) -> WebhookDeliveryResult:
        """Retry a delivery and return the new delivery summary."""
        data = await self._caller.invoke(
            endpoints.WEBHOOK_RETRY_DELIVERY,
            path_params={"delivery_id": delivery_id},
            idempotency_key=idempotency_key,
        )
        return WebhookDeliveryResult(data)
