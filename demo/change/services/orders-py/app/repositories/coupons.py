"""Reads coupons and counts their redemptions."""

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import CouponRow
from app.models import Coupon


class CouponsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_code(self, code: str) -> Coupon | None:
        row = self._session.scalars(select(CouponRow).where(CouponRow.code == code.upper())).first()
        if row is None:
            return None
        return Coupon(
            code=row.code,
            percent_off=row.percent_off,
            expires_at=row.expires_at,
            minimum_order_cents=row.minimum_order_cents,
            is_single_use=row.is_single_use,
        )

    def has_been_redeemed(self, code: str) -> bool:
        redemptions = self._session.scalar(select(CouponRow.redemptions).where(CouponRow.code == code))
        return bool(redemptions)

    def record_redemption(self, code: str) -> None:
        self._session.execute(
            update(CouponRow)
            .where(CouponRow.code == code)
            .values(redemptions=CouponRow.redemptions + 1)
        )
