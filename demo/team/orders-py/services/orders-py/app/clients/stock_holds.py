"""Client for stock holds in the catalog service.

A hold keeps stock for a pending order until it expires. Times go to the catalog
service as ISO 8601 strings in UTC, for example "2026-11-02T09:45:00+00:00", and
every call carries the request's ID in the X-Request-ID header.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from app.errors import UpstreamError
from app.middleware.request_id import REQUEST_ID_HEADER, current_request_id
from app.settings import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StockHold:
    hold_id: str
    order_id: int
    expires_at: datetime


class StockHoldsClient:
    def __init__(self, settings: Settings) -> None:
        self._http = httpx.Client(
            base_url=settings.catalog_base_url,
            timeout=settings.http_timeout_seconds,
        )

    def hold(self, order_id: int, skus: dict[str, int], expires_at: datetime) -> StockHold:
        """Hold stock for an order until ``expires_at``. ``skus`` maps SKU to quantity."""
        body = {"order_id": order_id, "items": skus, "expires_at": expires_at.astimezone(UTC).isoformat()}
        try:
            response = self._http.post("/holds", json=body, headers=_headers())
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.error("stock hold failed", extra={"order_id": order_id}, exc_info=exc)
            raise UpstreamError("catalog could not hold stock") from exc
        payload = response.json()
        return StockHold(payload["hold_id"], order_id, datetime.fromisoformat(payload["expires_at"]))

    def extend(self, hold: StockHold, expires_at: datetime) -> StockHold:
        """Keep the stock until ``expires_at`` instead."""
        body = {"expires_at": expires_at.astimezone(UTC).isoformat()}
        try:
            response = self._http.patch(f"/holds/{hold.hold_id}", json=body, headers=_headers())
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise UpstreamError(f"stock hold {hold.hold_id} could not be extended") from exc
        return StockHold(hold.hold_id, hold.order_id, expires_at)

    def release(self, hold: StockHold) -> None:
        try:
            response = self._http.delete(f"/holds/{hold.hold_id}", headers=_headers())
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.error("stock hold not released", extra={"order_id": hold.order_id}, exc_info=exc)
            raise UpstreamError(f"stock hold {hold.hold_id} could not be released") from exc

    def close(self) -> None:
        self._http.close()


def _headers() -> dict[str, str]:
    request_id = current_request_id()
    return {REQUEST_ID_HEADER: request_id} if request_id else {}
