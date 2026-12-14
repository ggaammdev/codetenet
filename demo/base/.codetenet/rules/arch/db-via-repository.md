---
id: arch/db-via-repository
title: Only repositories talk to the database
severity: must
languages: [python, typescript, java]
paths: ["services/**"]
exclude: ["**/tests/**", "**/src/test/**"]
---

Only repository classes run database queries. A repository is a class in a `repositories/` folder (Python and TypeScript) or a `repository/` package (Java). Handlers, controllers, services, clients, exporters and jobs get their data by calling repository methods.

What counts as database access: SQL text, and any call that runs a query or a write on a database handle, such as `session.execute(...)`, `session.query(...)`, `session.add(...)` (SQLAlchemy), `pool.query(...)` (node-postgres), and `jdbc.query(...)`, `jdbc.update(...)`, `jdbc.queryForObject(...)` (Spring `JdbcTemplate`).

What doesn't count: any of the above inside a repository class; defining tables, the engine or the connection pool (`db.py`, `db.ts`); passing a session or pool to a repository's constructor; calling a repository method whose name happens to contain "query" or "find"; and the query string of an HTTP request (`req.query`).

## Why

Queries spread over services and handlers can't be reused, tested or tuned in one place, and they skip the checks a repository applies (for example the status transitions of an order). A schema change then means hunting for SQL across the code base.

## Don't

```python
class RefundService:
    def complete(self, order_id: int) -> None:
        self._session.execute(update(OrderRow).where(OrderRow.id == order_id).values(status="refunded"))
```

```java
jdbc.update("UPDATE invoices SET status = 'PAID' WHERE id = ?", invoiceId);
```

## Do

```python
class RefundService:
    def complete(self, order_id: int) -> None:
        self._orders.set_status(order_id, OrderStatus.REFUNDED)
```

```java
invoiceRepository.updateStatus(invoiceId, InvoiceStatus.PAID);
```
