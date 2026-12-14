"""Request and response bodies of the orders API."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.models import Order, OrderLine, OrderStatus, Refund, RefundReason


class OrderLineIn(BaseModel):
    sku: str = Field(min_length=1, max_length=40)
    quantity: int = Field(ge=1, le=100)


class CreateOrderRequest(BaseModel):
    customer_id: int = Field(gt=0)
    currency: str = Field(pattern="^[A-Z]{3}$")
    lines: list[OrderLineIn] = Field(min_length=1)


class RefundRequest(BaseModel):
    amount_cents: int = Field(gt=0)
    reason: RefundReason
    comment: str | None = Field(default=None, max_length=500)


class OrderLineOut(BaseModel):
    sku: str
    quantity: int
    unit_price_cents: int
    total_cents: int

    @classmethod
    def from_line(cls, line: OrderLine) -> "OrderLineOut":
        return cls(
            sku=line.sku,
            quantity=line.quantity,
            unit_price_cents=line.unit_price_cents,
            total_cents=line.total_cents,
        )


class OrderOut(BaseModel):
    id: int
    customer_id: int
    currency: str
    status: OrderStatus
    created_at: datetime
    subtotal_cents: int
    coupon_code: str | None
    discount_cents: int
    total_cents: int
    lines: list[OrderLineOut]

    @classmethod
    def from_order(cls, order: Order) -> "OrderOut":
        return cls(
            id=order.id,
            customer_id=order.customer_id,
            currency=order.currency,
            status=order.status,
            created_at=order.created_at,
            subtotal_cents=order.subtotal_cents,
            coupon_code=order.coupon_code,
            discount_cents=order.discount_cents,
            total_cents=order.total_cents,
            lines=[OrderLineOut.from_line(line) for line in order.lines],
        )


class RefundOut(BaseModel):
    id: int
    order_id: int
    amount_cents: int
    reason: RefundReason
    created_at: datetime

    @classmethod
    def from_refund(cls, refund: Refund) -> "RefundOut":
        return cls(
            id=refund.id,
            order_id=refund.order_id,
            amount_cents=refund.amount_cents,
            reason=refund.reason,
            created_at=refund.created_at,
        )
