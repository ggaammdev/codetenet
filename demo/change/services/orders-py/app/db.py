"""Database engine, sessions and table definitions."""

from collections.abc import Iterator
from datetime import datetime

from sqlalchemy import ForeignKey, String, create_engine
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)

from app.settings import get_settings

engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class OrderRow(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(index=True)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime]
    payment_id: Mapped[str | None] = mapped_column(String(64))
    paid_at: Mapped[datetime | None]
    coupon_code: Mapped[str | None] = mapped_column(String(32))
    discount_cents: Mapped[int] = mapped_column(default=0)
    lines: Mapped[list["OrderLineRow"]] = relationship(lazy="selectin")


class OrderLineRow(Base):
    __tablename__ = "order_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    sku: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[int]
    unit_price_cents: Mapped[int]


class CustomerRow(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    country_code: Mapped[str] = mapped_column(String(2))


class CouponRow(Base):
    __tablename__ = "coupons"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    percent_off: Mapped[int]
    expires_at: Mapped[datetime | None]
    minimum_order_cents: Mapped[int] = mapped_column(default=0)
    is_single_use: Mapped[bool] = mapped_column(default=False)
    redemptions: Mapped[int] = mapped_column(default=0)


class RefundRow(Base):
    __tablename__ = "refunds"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    amount_cents: Mapped[int]
    reason: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime]
    payout_id: Mapped[str | None] = mapped_column(String(64))


def get_session() -> Iterator[Session]:
    """Yield a session for one request, commit on success and roll back on error."""
    with SessionLocal() as session, session.begin():
        yield session
