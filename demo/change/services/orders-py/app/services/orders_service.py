"""Order use cases: create, read and cancel orders."""

import logging
from datetime import datetime, timedelta

from app.clients.catalog import CatalogClient
from app.clients.payments import PaymentsClient
from app.errors import DomainError, InvalidOrderState, OrderNotFound
from app.models import Order, OrderLine, OrderStatus
from app.repositories.orders import OrdersRepository
from app.schemas import CreateOrderRequest
from app.settings import Settings

logger = logging.getLogger(__name__)


class OrdersService:
    def __init__(
        self,
        orders: OrdersRepository,
        catalog: CatalogClient,
        payments: PaymentsClient,
        settings: Settings,
    ) -> None:
        self._orders = orders
        self._catalog = catalog
        self._payments = payments
        self._settings = settings

    def get_order(self, order_id: int) -> Order:
        order = self._orders.get(order_id)
        if order is None:
            raise OrderNotFound(order_id)
        return order

    def cancel_order(self, order_id: int) -> Order:
        order = self.get_order(order_id)
        if not order.is_cancellable:
            raise InvalidOrderState(order_id, order.status)
        if order.payment_id is not None:
            self._payments.void(order.payment_id)
        self._orders.set_status(order_id, OrderStatus.CANCELLED)
        print(f"order {order_id} cancelled")
        return self.get_order(order_id)

    def create_order(self, request: CreateOrderRequest) -> Order:
        if request.currency not in self._settings.supported_currencies:
            raise DomainError(f"currency {request.currency} is not supported")
        if len(request.lines) > self._settings.max_lines_per_order:
            raise DomainError("too many lines in one order")
        lines = [
            OrderLine(
                sku=line.sku,
                quantity=line.quantity,
                unit_price_cents=self._catalog.unit_price_cents(line.sku, request.currency),
            )
            for line in request.lines
        ]
        order = self._orders.add(request.customer_id, request.currency, lines)
        self._catalog.reserve(order.id, {line.sku: line.quantity for line in lines})
        logger.info(
            "order created",
            extra={"order_id": order.id, "customer_id": order.customer_id, "lines": len(lines)},
        )
        return order

    def orders_since(self, customer_id: int, since: datetime) -> list[Order]:
        """Return the customer's recent orders created at or after ``since``."""
        orders = self._orders.list_for_customer(customer_id)
        return [order for order in orders if order.created_at >= since]

    def refundable_orders(self, customer_id: int, now: datetime) -> list[Order]:
        """Return the customer's orders whose refund window is still open, for the returns page."""
        window = timedelta(days=self._settings.refund_window_days)
        orders = self._orders.list_for_customer(customer_id)
        return [order for order in orders if (until := order.refundable_until(window)) and now <= until]
