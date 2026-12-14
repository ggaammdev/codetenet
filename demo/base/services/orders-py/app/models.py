"""Domain objects of the orders service. Money is in integer cents."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class OrderStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class OrderLine:
    sku: str
    quantity: int
    unit_price_cents: int

    @property
    def total_cents(self) -> int:
        return self.quantity * self.unit_price_cents


@dataclass
class Order:
    id: int
    customer_id: int
    currency: str
    status: OrderStatus
    created_at: datetime
    lines: list[OrderLine] = field(default_factory=list)
    payment_id: str | None = None
    paid_at: datetime | None = None

    @property
    def subtotal_cents(self) -> int:
        return sum(line.total_cents for line in self.lines)

    @property
    def is_cancellable(self) -> bool:
        return self.status in (OrderStatus.PENDING, OrderStatus.PAID)


@dataclass(frozen=True)
class Customer:
    id: int
    email: str
    full_name: str
    country_code: str
