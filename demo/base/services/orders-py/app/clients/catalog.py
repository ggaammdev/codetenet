"""Client for the catalog service, which owns products and prices."""

import logging

import httpx

from app.errors import UnknownProduct, UpstreamError
from app.settings import Settings

logger = logging.getLogger(__name__)


class CatalogClient:
    def __init__(self, settings: Settings) -> None:
        self._http = httpx.Client(
            base_url=settings.catalog_base_url,
            timeout=settings.http_timeout_seconds,
        )

    def unit_price_cents(self, sku: str, currency: str) -> int:
        """Return the current price of one unit in whole cents."""
        try:
            response = self._http.get(f"/products/{sku}/price", params={"currency": currency})
        except httpx.HTTPError as exc:
            raise UpstreamError("catalog unavailable") from exc
        if response.status_code == 404:
            raise UnknownProduct(sku)
        response.raise_for_status()
        return int(response.json()["unit_price_cents"])

    def reserve(self, order_id: int, skus: dict[str, int]) -> None:
        """Reserve stock for an order. ``skus`` maps SKU to quantity."""
        try:
            response = self._http.post(f"/reservations/{order_id}", json={"items": skus})
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.error("stock reservation failed", extra={"order_id": order_id}, exc_info=exc)
            raise UpstreamError("catalog could not reserve stock") from exc

    def close(self) -> None:
        self._http.close()
