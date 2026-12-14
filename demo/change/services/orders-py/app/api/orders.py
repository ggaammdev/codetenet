"""HTTP endpoints for orders."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.clients.catalog import CatalogClient
from app.clients.notifications import NotificationsClient
from app.clients.payments import PaymentsClient
from app.db import get_session
from app.repositories.coupons import CouponsRepository
from app.repositories.orders import OrdersRepository
from app.repositories.refunds import RefundsRepository
from app.schemas import CreateOrderRequest, OrderOut, RefundOut, RefundRequest
from app.services.discounts import DiscountService
from app.services.orders_service import OrdersService
from app.services.refunds import RefundService
from app.settings import get_settings

router = APIRouter(prefix="/orders", tags=["orders"])


def get_orders_service(session: Session = Depends(get_session)) -> OrdersService:
    settings = get_settings()
    return OrdersService(
        orders=OrdersRepository(session),
        catalog=CatalogClient(settings),
        payments=PaymentsClient(settings),
        settings=settings,
    )


def get_discount_service(session: Session = Depends(get_session)) -> DiscountService:
    return DiscountService(OrdersRepository(session), CouponsRepository(session), get_settings())


def get_refund_service(session: Session = Depends(get_session)) -> RefundService:
    settings = get_settings()
    return RefundService(
        session=session,
        orders=OrdersRepository(session),
        refunds=RefundsRepository(session),
        payments=PaymentsClient(settings),
        notifications=NotificationsClient(settings),
        settings=settings,
    )


@router.post("", status_code=201, response_model=OrderOut)
def create_order(
    body: CreateOrderRequest,
    service: OrdersService = Depends(get_orders_service),
) -> OrderOut:
    return OrderOut.from_order(service.create_order(body))


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, service: OrdersService = Depends(get_orders_service)) -> OrderOut:
    return OrderOut.from_order(service.get_order(order_id))


@router.get("", response_model=list[OrderOut])
def list_orders(
    customer_id: int,
    since: datetime,
    service: OrdersService = Depends(get_orders_service),
) -> list[OrderOut]:
    return [OrderOut.from_order(order) for order in service.orders_since(customer_id, since)]


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order(order_id: int, service: OrdersService = Depends(get_orders_service)) -> OrderOut:
    return OrderOut.from_order(service.cancel_order(order_id))


@router.get("/{order_id}/coupon-preview")
def preview_coupon(
    order_id: int,
    code: str = Query(min_length=3, max_length=32),
    discounts: DiscountService = Depends(get_discount_service),
) -> dict[str, int]:
    return {"discount_cents": discounts.preview_discount_cents(order_id, code)}


@router.post("/{order_id}/coupon", response_model=OrderOut)
async def apply_coupon(
    order_id: int,
    request: Request,
    discounts: DiscountService = Depends(get_discount_service),
) -> OrderOut:
    code = (await request.json())["code"]
    return OrderOut.from_order(discounts.apply_coupon(order_id, code))


@router.post("/{order_id}/refunds", status_code=201, response_model=RefundOut)
def refund_order(
    order_id: int,
    body: RefundRequest,
    orders: OrdersService = Depends(get_orders_service),
    refunds: RefundService = Depends(get_refund_service),
) -> RefundOut:
    order = orders.get_order(order_id)
    if order.paid_at is None or datetime.now(UTC) - order.paid_at > timedelta(days=30):
        raise HTTPException(status_code=409, detail="the refund window has closed")
    result = refunds.refund(order_id, body.amount_cents, body.reason)
    if result.refund is None:
        raise HTTPException(status_code=502, detail=result.failure)
    return RefundOut.from_refund(result.refund)
