"""Unit tests for OrdersService with in-memory fakes."""

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from app.errors import InvalidOrderState, OrderNotFound
from app.models import Order, OrderLine, OrderStatus
from app.services.orders_service import OrdersService
from app.settings import Settings


def make_order(status: OrderStatus = OrderStatus.PAID) -> Order:
    return Order(
        id=7,
        customer_id=42,
        currency="EUR",
        status=status,
        created_at=datetime(2026, 11, 2, 9, 30, tzinfo=UTC),
        lines=[OrderLine("SKU-1", 2, 1250), OrderLine("SKU-2", 1, 499)],
        payment_id="pay_123",
    )


def make_service(order: Order | None) -> tuple[OrdersService, Mock, Mock]:
    orders = Mock()
    orders.get.return_value = order
    payments = Mock()
    service = OrdersService(orders, Mock(), payments, Settings())
    return service, orders, payments


def test_subtotal_adds_up_all_lines() -> None:
    assert make_order().subtotal_cents == 2999


def test_cancel_voids_the_payment() -> None:
    service, orders, payments = make_service(make_order())
    service.cancel_order(7)
    payments.void.assert_called_once_with("pay_123")
    orders.set_status.assert_called_once_with(7, OrderStatus.CANCELLED)


def test_shipped_order_cannot_be_cancelled() -> None:
    service, _, _ = make_service(make_order(OrderStatus.SHIPPED))
    with pytest.raises(InvalidOrderState):
        service.cancel_order(7)


def test_missing_order_raises_not_found() -> None:
    service, _, _ = make_service(None)
    with pytest.raises(OrderNotFound):
        service.get_order(99)
