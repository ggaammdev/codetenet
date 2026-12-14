"""Command for the operations team: lists refunds that were never paid out.

Run it with ``python -m app.cli.reconcile_refunds [--limit N]``. It prints one
line per refund with the state of the original payment, so the output can be
pasted into the incident ticket.
"""

import argparse
import logging

from app.clients.payments import PaymentsClient, PaymentsError
from app.db import SessionLocal
from app.repositories.orders import OrdersRepository
from app.repositories.refunds import RefundsRepository
from app.settings import get_settings

logger = logging.getLogger(__name__)


def main() -> int:
    parser = argparse.ArgumentParser(description="List refunds that have no payout yet.")
    parser.add_argument("--limit", type=int, default=100, help="the most refunds to list")
    args = parser.parse_args()

    payments = PaymentsClient(get_settings())
    failures = 0
    with SessionLocal() as session, session.begin():
        orders = OrdersRepository(session)
        refunds = RefundsRepository(session)
        for refund in refunds.without_payout(args.limit):
            order = orders.get(refund.order_id)
            if order is None or order.payment_id is None:
                logger.error("refund without a paid order", extra={"refund_id": refund.id})
                failures += 1
                continue
            try:
                state = payments.status(order.payment_id).state
            except PaymentsError as exc:
                logger.error("payment state unknown", extra={"refund_id": refund.id}, exc_info=exc)
                state = "unknown"
                failures += 1
            print(f"{refund.id:>8}  {order.id:>8}  {refund.amount_cents:>10}  {state}")  # codetenet: allow python/no-print operators read this table in the terminal
    payments.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
