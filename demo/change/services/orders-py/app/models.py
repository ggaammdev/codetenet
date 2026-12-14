"""Domain objects of the orders service. Money is in integer cents."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum


class OrderStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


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
    coupon_code: str | None = None
    discount_cents: int = 0

    @property
    def subtotal_cents(self) -> int:
        return sum(line.total_cents for line in self.lines)

    @property
    def total_cents(self) -> int:
        return self.subtotal_cents - self.discount_cents

    @property
    def is_cancellable(self) -> bool:
        return self.status in (OrderStatus.PENDING, OrderStatus.PAID)

    def refundable_until(self, window: timedelta) -> datetime | None:
        """Return the end of the refund window, or None if the order was never paid."""
        if self.paid_at is None:
            return None
        return self.paid_at + window


@dataclass(frozen=True)
class Customer:
    id: int
    email: str
    full_name: str
    country_code: str


@dataclass(frozen=True)
class Coupon:
    code: str
    percent_off: int
    expires_at: datetime | None
    minimum_order_cents: int
    is_single_use: bool


class RefundReason(StrEnum):
    DAMAGED = "damaged"
    NOT_AS_DESCRIBED = "not_as_described"
    CHANGED_MIND = "changed_mind"


@dataclass(frozen=True)
class Refund:
    id: int
    order_id: int
    amount_cents: int
    reason: RefundReason
    created_at: datetime
    payout_id: str | None = None


@dataclass(frozen=True)
class RefundResult:
    refund: Refund | None
    failure: str | None = None

    @classmethod
    def failed(cls, failure: str) -> "RefundResult":
        return cls(refund=None, failure=failure)

    @property
    def is_success(self) -> bool:
        return self.failure is None
