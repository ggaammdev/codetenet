"""Events the orders service publishes when an order changes.

Each event is a JSON object on the topic "orders.v1". Its times are ISO 8601
strings in UTC, such as "2026-11-02T09:30:00+00:00", so consumers in every
language read them the same way. The ID of the request that caused the event
goes in the message's X-Request-ID header.
"""

from collections.abc import Callable
from datetime import UTC, datetime

from app.middleware.request_id import REQUEST_ID_HEADER, current_request_id
from app.models import Order

ORDERS_TOPIC = "orders.v1"

Publish = Callable[[str, dict[str, object], dict[str, str]], None]
"""Sends one event body, with its message headers, to a topic of the broker."""


def iso_utc(moment: datetime) -> str:
    """Return ``moment`` as an ISO 8601 string in UTC."""
    return moment.astimezone(UTC).isoformat()


class OrderEvents:
    def __init__(self, publish: Publish) -> None:
        self._publish = publish

    def created(self, order: Order) -> None:
        self._send(
            {
                "type": "order.created",
                "order_id": order.id,
                "customer_id": order.customer_id,
                "currency": order.currency,
                "subtotal_cents": order.subtotal_cents,
                "occurred_at": iso_utc(order.created_at),
            }
        )

    def paid(self, order: Order, paid_at: datetime) -> None:
        self._send(
            {
                "type": "order.paid",
                "order_id": order.id,
                "payment_id": order.payment_id,
                "subtotal_cents": order.subtotal_cents,
                "occurred_at": iso_utc(paid_at),
            }
        )

    def cancelled(self, order: Order, cancelled_at: datetime) -> None:
        self._send(
            {
                "type": "order.cancelled",
                "order_id": order.id,
                "occurred_at": iso_utc(cancelled_at),
            }
        )

    def _send(self, event: dict[str, object]) -> None:
        request_id = current_request_id()
        headers = {REQUEST_ID_HEADER: request_id} if request_id else {}
        self._publish(ORDERS_TOPIC, event, headers)
