---
id: py-typing/builtin-generics
title: Write type hints with built-in generics and the | operator
severity: should
languages: [python]
---

Write type hints in the modern form: built-in collection types (`list[Order]`, `dict[str, int]`, `tuple[str, ...]`, `set[str]`), `X | None` for a value that may be missing and `X | Y` for a union, and abstract types such as `Iterator`, `Iterable`, `Sequence`, `Mapping` and `Callable` imported from `collections.abc`.

This breaks the rule:

- `Optional[X]` and `Union[X, Y]`;
- `List`, `Dict`, `Tuple`, `Set`, `FrozenSet` and `Type` from `typing`;
- importing `Iterator`, `Iterable`, `Sequence`, `Mapping` or `Callable` from `typing` instead of `collections.abc`.

This doesn't break the rule:

- generic types of libraries, such as SQLAlchemy's `Mapped[str | None]`;
- string forward references (`-> "OrderOut"`, `Mapped[list["OrderLineRow"]]`);
- names from `typing` that have no built-in form, such as `Literal`, `Protocol`, `TypeVar`, `cast` and `TYPE_CHECKING`.

## Why

One spelling for each type keeps signatures short, readable and searchable. The built-in forms work on every Python version we run, and the `typing` aliases are deprecated.

## Don't

```python
from typing import List, Optional

def get(self, order_id: int) -> Optional[Order]: ...
def list_for_customer(self, customer_id: int) -> List[Order]: ...
```

## Do

```python
def get(self, order_id: int) -> Order | None: ...
def list_for_customer(self, customer_id: int) -> list[Order]: ...
```
