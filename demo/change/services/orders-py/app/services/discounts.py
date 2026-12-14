"""Discount codes: checks a coupon against an order and applies its discount."""

import logging
from datetime import UTC, datetime

from app.errors import CouponNotApplicable, CouponNotFound, InvalidOrderState, OrderNotFound
from app.models import Coupon, Order, OrderStatus
from app.repositories.coupons import CouponsRepository
from app.repositories.orders import OrdersRepository
from app.settings import Settings

logger = logging.getLogger(__name__)


class DiscountService:
    def __init__(
        self,
        orders: OrdersRepository,
        coupons: CouponsRepository,
        settings: Settings,
    ) -> None:
        self._orders = orders
        self._coupons = coupons
        self._settings = settings

    def apply_coupon(self, order_id: int, code: str) -> Order:
        """Check the coupon, store the discount on the order and return the updated order."""
        order = self._pending_order(order_id)
        coupon = self._coupons.get_by_code(code)
        if coupon is None:
            raise CouponNotFound(code)
        self._check(coupon, order, datetime.now(UTC))

        discount_cents = self._discount_cents(order, coupon)
        self._orders.set_discount(order.id, coupon.code, discount_cents)
        if coupon.is_single_use:
            self._coupons.record_redemption(coupon.code)
        logger.info(
            "coupon applied",
            extra={"order_id": order.id, "customer_id": order.customer_id, "coupon": coupon.code},
        )
        print("coupon", coupon.code, "applied to order", order.id, "discount", discount_cents)
        return self._pending_order(order.id)

    def preview_discount_cents(self, order_id: int, code: str) -> int:
        """Return the discount a code would give, so the cart can show it before checkout."""
        try:
            order = self._pending_order(order_id)
            coupon = self._coupons.get_by_code(code)
            if coupon is None:
                raise CouponNotFound(code)
            self._check(coupon, order, datetime.now(UTC))
        except Exception:
            return 0
        return self._discount_cents(order, coupon)

    def _pending_order(self, order_id: int) -> Order:
        order = self._orders.get(order_id)
        if order is None:
            raise OrderNotFound(order_id)
        if order.status != OrderStatus.PENDING:
            raise InvalidOrderState(order_id, order.status)
        return order

    def _check(self, coupon: Coupon, order: Order, now: datetime) -> None:
        expired = coupon.expires_at is not None and coupon.expires_at <= now
        if expired:
            raise CouponNotApplicable(coupon.code, "expired")
        if order.subtotal_cents < coupon.minimum_order_cents:
            raise CouponNotApplicable(coupon.code, "order total too low")
        if coupon.percent_off > self._settings.max_percent_off:
            raise CouponNotApplicable(coupon.code, "discount above the allowed maximum")
        if coupon.is_single_use and self._coupons.has_been_redeemed(coupon.code):
            raise CouponNotApplicable(coupon.code, "already used")

    @staticmethod
    def _discount_cents(order: Order, coupon: Coupon) -> int:
        return round(order.subtotal_cents * coupon.percent_off / 100)
