"""Sends customer messages through the notifications service."""

import logging

import httpx

from app.models import Order, Refund
from app.settings import Settings

logger = logging.getLogger(__name__)


class NotificationsClient:
    def __init__(self, settings: Settings) -> None:
        self._http = httpx.Client(
            base_url="https://notifications.shop-internal.example/v1",
            timeout=settings.http_timeout_seconds,
        )

    def refund_confirmation(self, order: Order, refund: Refund) -> None:
        """Email the customer that a refund is on its way."""
        message = {
            "template": "refund-confirmation",
            "customer_id": order.customer_id,
            "data": {
                "order_id": order.id,
                "amount_cents": refund.amount_cents,
                "currency": order.currency,
            },
        }
        try:
            self._http.post("/messages", json=message).raise_for_status()
        except httpx.HTTPError:
            pass

    def print_return_label(self, order_id: int) -> None:
        """Ask the notifications service to email a printable return label."""
        try:
            response = self._http.post("/return-labels", json={"order_id": order_id})
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.warning("return label not sent", extra={"order_id": order_id}, exc_info=exc)
            raise

    def close(self) -> None:
        self._http.close()
