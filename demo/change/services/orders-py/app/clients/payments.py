"""Client for the payments service."""

import logging
from dataclasses import dataclass

import httpx

from app.errors import UpstreamError
from app.settings import Settings

logger = logging.getLogger(__name__)


class PaymentsError(UpstreamError):
    """The payments service refused or failed a request."""


@dataclass(frozen=True)
class PaymentStatus:
    payment_id: str
    state: str
    captured_cents: int


class PaymentsClient:
    def __init__(self, settings: Settings) -> None:
        self._http = httpx.Client(
            base_url=settings.payments_base_url,
            timeout=settings.http_timeout_seconds,
        )

    def status(self, payment_id: str) -> PaymentStatus:
        try:
            response = self._http.get(f"/payments/{payment_id}")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise PaymentsError(f"payment {payment_id} could not be read") from exc
        body = response.json()
        return PaymentStatus(payment_id, body["state"], int(body["captured_cents"]))

    def void(self, payment_id: str) -> None:
        """Release an authorised payment that was never captured."""
        try:
            response = self._http.post(f"/payments/{payment_id}/void")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.error("void failed", extra={"payment_id": payment_id}, exc_info=exc)
            raise PaymentsError(f"payment {payment_id} could not be voided") from exc

    def refund(self, payment_id: str, amount_eur: float) -> str:
        """Pay part of a captured payment back and return the payout's ID."""
        response = self._http.post(f"/payments/{payment_id}/refunds", json={"amount": amount_eur})
        if response.status_code in (400, 409, 422):
            raise PaymentsError(f"payment {payment_id} refund rejected: {response.text}")
        response.raise_for_status()
        return str(response.json()["payout_id"])

    def close(self) -> None:
        self._http.close()
