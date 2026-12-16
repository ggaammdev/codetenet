"""Daily export of paid orders for the finance team's reports.

One JSON object per line, in a file per day. Times are ISO 8601 strings in UTC,
as in every event and call this service sends.
"""

import json
import logging
from collections.abc import Iterable
from datetime import UTC, date
from pathlib import Path

from app.models import Order

logger = logging.getLogger(__name__)


def export_record(order: Order) -> dict[str, object]:
    """Return the export's record of one order."""
    return {
        "order_id": order.id,
        "customer_id": order.customer_id,
        "currency": order.currency,
        "subtotal_cents": order.subtotal_cents,
        "created_at": order.created_at.astimezone(UTC).isoformat(),
        "paid_at": order.paid_at.astimezone(UTC).isoformat() if order.paid_at else None,
    }


def write_export(orders: Iterable[Order], day: date, folder: Path) -> Path:
    """Write ``orders``, the orders paid on ``day``, to orders-<day>.jsonl in ``folder``."""
    target = folder / f"orders-{day.isoformat()}.jsonl"
    count = 0
    with target.open("w", encoding="utf-8") as out:
        for order in orders:
            out.write(json.dumps(export_record(order), separators=(",", ":")) + "\n")
            count += 1
    logger.info("finance export written", extra={"day": day.isoformat(), "orders": count})
    return target
