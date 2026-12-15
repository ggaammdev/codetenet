---
id: py-data/repositories-return-domain-objects
title: Repositories return domain objects, never ORM rows
severity: must
languages: [python]
paths: ["**/app/repositories/**"]
---

The public methods of a repository return domain objects from `app/models.py` (such as `Order`, `Refund` or `Coupon`, a list of them, or `None`) or plain values (`int`, `bool`, `str`). SQLAlchemy row classes from `app/db.py` (`OrderRow`, `RefundRow`, `CouponRow`) and SQLAlchemy results stay inside the repository module: each repository converts its rows before it returns them, usually with a module-private function such as `_to_order(row)`.

This breaks the rule:

- a public method whose return type or returned value is a row class or contains one (`-> OrderRow`, `-> list[RefundRow]`, `return row`);
- returning a SQLAlchemy `Result`, `ScalarResult` or `Row`, a `select(...)` statement, or the session;
- a public method that takes a row object as a parameter, so that callers have to hold rows.

This doesn't break the rule:

- module-private helpers, whose names start with `_`, that take a row and return a domain object (`_to_order(row: OrderRow) -> Order`);
- creating, reading and updating rows inside a method (`row = RefundRow(...)`, `self._session.get(OrderRow, order_id)`, `update(OrderRow)`), when the method returns a converted object, a plain value or `None`;
- plain values computed by a query, such as a sum of cents (`int(self._session.scalar(query) or 0)`) or a flag (`bool(redemptions)`).

## Why

Rows are bound to the session that loaded them. Used after the session has closed, they raise `DetachedInstanceError` or run unexpected queries, and changing one of their attributes writes to the database at the next flush. Domain objects are plain values that are safe to pass around and easy to test, and the tables can change without touching the services.

## Don't

```python
def get(self, order_id: int) -> OrderRow | None:
    return self._session.get(OrderRow, order_id)
```

## Do

```python
def get(self, order_id: int) -> Order | None:
    row = self._session.get(OrderRow, order_id)
    return _to_order(row) if row else None
```
