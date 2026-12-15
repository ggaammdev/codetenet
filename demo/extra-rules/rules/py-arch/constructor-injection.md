---
id: py-arch/constructor-injection
title: Services receive their collaborators through the constructor
severity: should
languages: [python]
paths: ["**/app/services/**"]
---

A service class gets every collaborator it works with (repositories, clients of other services, the `Settings` and any other object it calls) as a parameter of its `__init__`, and keeps each one in a private attribute (`self._orders`, `self._settings`). Services are wired in one place: the dependency providers in `app/api/` (such as `get_orders_service()`) and the command entry points in `app/cli/`.

This breaks the rule, in a module under `app/services/`:

- creating a collaborator in `__init__` or in a method: `OrdersRepository(session)`, `PaymentsClient(settings)`, `httpx.Client(...)`, `SessionLocal()`;
- fetching one from a global: calling `get_settings()` or `get_session()`, or using a repository or client instance created at module level;
- a constructor parameter that falls back to a collaborator of its own, such as `payments: PaymentsClient | None = None` followed by `payments or PaymentsClient(get_settings())`.

This doesn't break the rule:

- creating values: domain objects and results (`OrderLine(...)`, `RefundResult.failed(...)`), errors (`raise OrderNotFound(order_id)`), `timedelta(...)`, lists and dicts;
- reading the clock with `datetime.now(UTC)`, and logging through the module's `logger`;
- module-level constants and helper functions of the same module;
- which collaborators a service has and what it does with them: this rule judges only how it gets them.

## Why

A service that builds its own repositories and clients hides what it depends on and can't be tested with fakes. When everything comes in through the constructor, the signature lists the dependencies, tests pass in-memory fakes, and the wiring lives in one place.

## Don't

```python
class ReceiptService:
    def __init__(self) -> None:
        self._orders = OrdersRepository(SessionLocal())
        self._settings = get_settings()
```

## Do

```python
class ReceiptService:
    def __init__(self, orders: OrdersRepository, settings: Settings) -> None:
        self._orders = orders
        self._settings = settings
```
