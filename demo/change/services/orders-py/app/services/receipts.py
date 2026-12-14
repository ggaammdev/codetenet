"""Plain-text receipts that customers can download for their orders."""

from app.errors import OrderNotFound
from app.models import Order
from app.repositories.orders import OrdersRepository

LINE_WIDTH = 48


def format_amount(amount_cents: int, currency: str) -> str:
    """Show whole cents as text for people, for example 1250 as "12.50 EUR"."""
    return f"{amount_cents / 100:.2f} {currency}"


def _row(label: str, amount_cents: int, currency: str) -> str:
    amount_text = format_amount(amount_cents, currency)
    width = LINE_WIDTH - len(amount_text)
    return label[: width - 1].ljust(width) + amount_text


class ReceiptService:
    def __init__(self, orders: OrdersRepository) -> None:
        self._orders = orders

    def receipt_text(self, order_id: int) -> str:
        """The receipt of an order, one line per order line and the totals."""
        order = self._orders.get(order_id)
        if order is None:
            raise OrderNotFound(order_id)
        return "\n".join(self._rows(order))

    def _rows(self, order: Order) -> list[str]:
        rows = [f"Order {order.id}", "-" * LINE_WIDTH]
        for line in order.lines:
            rows.append(_row(f"{line.quantity} x {line.sku}", line.total_cents, order.currency))
        rows.append("-" * LINE_WIDTH)
        rows.append(_row("Subtotal", order.subtotal_cents, order.currency))
        if order.discount_cents:
            rows.append(_row(f"Coupon {order.coupon_code}", -order.discount_cents, order.currency))
        rows.append(_row("Total", order.total_cents, order.currency))
        return rows
