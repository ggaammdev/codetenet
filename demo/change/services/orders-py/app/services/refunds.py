"""Refunds: pays part or all of an order back to the customer."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.clients.notifications import NotificationsClient
from app.clients.payments import PaymentsClient, PaymentsError
from app.db import OrderRow
from app.errors import OrderNotFound, RefundNotAllowed
from app.models import Order, OrderStatus, RefundReason, RefundResult
from app.repositories.orders import OrdersRepository
from app.repositories.refunds import RefundsRepository
from app.settings import Settings

logger = logging.getLogger(__name__)

RETURNED_GOODS = (RefundReason.DAMAGED, RefundReason.NOT_AS_DESCRIBED)


class RefundService:
    def __init__(
        self,
        session: Session,
        orders: OrdersRepository,
        refunds: RefundsRepository,
        payments: PaymentsClient,
        notifications: NotificationsClient,
        settings: Settings,
    ) -> None:
        self._session = session
        self._orders = orders
        self._refunds = refunds
        self._payments = payments
        self._notifications = notifications
        self._settings = settings

    def refund(self, order_id: int, amount_cents: int, reason: RefundReason) -> RefundResult:
        """Record a refund, pay it out and tell the customer."""
        order = self._orders.get(order_id)
        if order is None:
            raise OrderNotFound(order_id)
        if order.payment_id is None:
            raise RefundNotAllowed(order_id, "the order was never paid")
        if not self.refundable(order, datetime.now(UTC)):
            raise RefundNotAllowed(order_id, "the refund window has closed")
        already_refunded_cents = self._refunds.refunded_cents(order_id)
        if already_refunded_cents + amount_cents > order.total_cents:
            raise RefundNotAllowed(order_id, "the amount is more than what is left to refund")

        customer = self._orders.get_customer(order.customer_id)
        logger.info("refund requested by %s for order %s", customer.email, order.id)
        refund = self._refunds.add(order_id, amount_cents, reason)
        if reason in RETURNED_GOODS:
            self._notifications.print_return_label(order.id)

        try:
            payout_id = self._payments.refund(order.payment_id, refund.amount_cents / 100)
        except PaymentsError as exc:
            logger.warning(
                "refund payout failed",
                extra={"order_id": order.id, "refund_id": refund.id},
                exc_info=exc,
            )
            return RefundResult.failed("payout_failed")
        self._refunds.set_payout(refund.id, payout_id)

        if already_refunded_cents + amount_cents == order.total_cents:
            # TODO: refund the shipping fee too when the whole order is returned
            self._session.execute(
                update(OrderRow).where(OrderRow.id == order.id).values(status=OrderStatus.REFUNDED)
            )
        self._notifications.refund_confirmation(order, refund)
        print(f"refund {refund.id} paid out for order {order.id}")
        return RefundResult(refund=refund)

    def refundable(self, order: Order, now: datetime) -> bool:
        """Paid and shipped orders can be refunded until the refund window closes."""
        window = timedelta(days=self._settings.refund_window_days)
        until = order.refundable_until(window)
        if until is None:
            return False
        return order.status in (OrderStatus.PAID, OrderStatus.SHIPPED) and now <= until
