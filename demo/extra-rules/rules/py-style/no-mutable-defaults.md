---
id: py-style/no-mutable-defaults
title: No mutable default values
severity: must
languages: [python]
---

Default values of function parameters and dataclass fields are immutable: `None`, numbers, strings, booleans, tuples, frozensets or enum members. A dataclass field that starts as an empty list or dict uses `field(default_factory=list)`; a parameter defaults to `None` or an empty tuple, and the function builds its own list.

This breaks the rule:

- a parameter whose default is a list, dict or set: a literal (`[]`, `{}`, `{"EUR"}`), a comprehension, or a call such as `list()`, `dict()` or `set()`;
- a dataclass field whose default is a mutable object instead of `field(default_factory=...)`.

This doesn't break the rule:

- markers that a framework evaluates for each call or instance: FastAPI's `Depends(...)`, `Query(...)` and `Body(...)`, pydantic's `Field(...)`, and SQLAlchemy's `mapped_column(default=...)`;
- `field(default_factory=list)` in a dataclass, and pydantic's configuration attribute `model_config = SettingsConfigDict(...)` or `ConfigDict(...)`;
- tuple and frozenset defaults (`supported_currencies: tuple[str, ...] = ("EUR", "GBP")`), and module-level constants;
- dicts and lists passed as arguments in a call (`extra={"order_id": order.id}`, `json={"items": skus}`): only default values are covered.

## Why

Python creates a default value once, when the function is defined, and every call shares it. A list or dict default that one call changes keeps the change for the next call, so data from one request leaks into the next, and a single test doesn't show it.

## Don't

```python
def with_lines(order: Order, extra: list[OrderLine] = []) -> list[OrderLine]:
    extra.extend(order.lines)
    return extra
```

## Do

```python
def with_lines(order: Order, extra: tuple[OrderLine, ...] = ()) -> list[OrderLine]:
    return [*extra, *order.lines]
```
