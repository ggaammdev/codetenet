"""Reads and writes orders and customers."""

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import CustomerRow, OrderLineRow, OrderRow
from app.models import Customer, Order, OrderLine, OrderStatus


class OrdersRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, order_id: int) -> Order | None:
        row = self._session.get(OrderRow, order_id)
        return _to_order(row) if row else None

    def list_for_customer(self, customer_id: int, limit: int = 20) -> list[Order]:
        query = (
            select(OrderRow)
            .where(OrderRow.customer_id == customer_id)
            .order_by(OrderRow.created_at.desc())
            .limit(limit)
        )
        return [_to_order(row) for row in self._session.scalars(query)]

    def add(self, customer_id: int, currency: str, lines: list[OrderLine]) -> Order:
        row = OrderRow(
            customer_id=customer_id,
            currency=currency,
            status=OrderStatus.PENDING,
            created_at=datetime.now(UTC),
        )
        row.lines = [
            OrderLineRow(sku=line.sku, quantity=line.quantity, unit_price_cents=line.unit_price_cents)
            for line in lines
        ]
        self._session.add(row)
        self._session.flush()
        return _to_order(row)

    def set_status(self, order_id: int, status: OrderStatus) -> None:
        self._session.execute(update(OrderRow).where(OrderRow.id == order_id).values(status=status))

    def set_discount(self, order_id: int, coupon_code: str, discount_cents: int) -> None:
        self._session.execute(
            update(OrderRow)
            .where(OrderRow.id == order_id)
            .values(coupon_code=coupon_code, discount_cents=discount_cents)
        )

    def get_customer(self, customer_id: int) -> Customer | None:
        row = self._session.get(CustomerRow, customer_id)
        if row is None:
            return None
        return Customer(id=row.id, email=row.email, full_name=row.full_name, country_code=row.country_code)


def _to_order(row: OrderRow) -> Order:
    return Order(
        id=row.id,
        customer_id=row.customer_id,
        currency=row.currency,
        status=OrderStatus(row.status),
        created_at=row.created_at,
        lines=[OrderLine(line.sku, line.quantity, line.unit_price_cents) for line in row.lines],
        payment_id=row.payment_id,
        paid_at=row.paid_at,
        coupon_code=row.coupon_code,
        discount_cents=row.discount_cents,
    )
