"""HTTP endpoints for orders."""

from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.clients.catalog import CatalogClient
from app.clients.payments import PaymentsClient
from app.db import get_session
from app.repositories.orders import OrdersRepository
from app.schemas import CreateOrderRequest, OrderOut
from app.services.orders_service import OrdersService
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
