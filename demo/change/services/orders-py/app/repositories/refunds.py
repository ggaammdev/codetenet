"""Stores refunds of orders."""

from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db import RefundRow
from app.models import Refund, RefundReason


class RefundsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, order_id: int, amount_cents: int, reason: RefundReason) -> Refund:
        row = RefundRow(
            order_id=order_id,
            amount_cents=amount_cents,
            reason=reason,
            created_at=datetime.now(UTC),
        )
        self._session.add(row)
        self._session.flush()
        return _to_refund(row)

    def set_payout(self, refund_id: int, payout_id: str) -> None:
        self._session.execute(update(RefundRow).where(RefundRow.id == refund_id).values(payout_id=payout_id))

    def refunded_cents(self, order_id: int) -> int:
        query = select(func.coalesce(func.sum(RefundRow.amount_cents), 0)).where(RefundRow.order_id == order_id)
        return int(self._session.scalar(query) or 0)

    def without_payout(self, limit: int = 100) -> list[Refund]:
        query = select(RefundRow).where(RefundRow.payout_id.is_(None)).order_by(RefundRow.id).limit(limit)
        return [_to_refund(row) for row in self._session.scalars(query)]


def _to_refund(row: RefundRow) -> Refund:
    return Refund(
        id=row.id,
        order_id=row.order_id,
        amount_cents=row.amount_cents,
        reason=RefundReason(row.reason),
        created_at=row.created_at,
        payout_id=row.payout_id,
    )
