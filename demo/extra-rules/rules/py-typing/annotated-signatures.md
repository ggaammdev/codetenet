---
id: py-typing/annotated-signatures
title: Annotate every parameter and return type
severity: should
languages: [python]
---

Every function and method our code defines has a type annotation on each parameter and a return type, including `-> None` for functions that return nothing. This covers module functions, methods, `__init__`, static and class methods, nested and async functions, FastAPI route functions and test functions.

This breaks the rule:

- a parameter without an annotation, other than `self` and `cls`, also when it has a default (`limit=20` instead of `limit: int = 20`);
- a `def` without a return annotation, including `__init__`, test functions and functions that return nothing.

This doesn't break the rule:

- `self` and `cls`, which are never annotated;
- a signature spread over several lines, whose return type stands on the closing line (`) -> RefundOut:`): judge the whole signature, not the `def` line alone;
- a return type written as a string forward reference (`-> "OrderOut"`);
- local variables, attributes and module-level names without annotations: the rule covers only function signatures;
- lambdas.

## Why

The annotations are what the type checker checks and what the editor uses to find callers and mistakes. An unannotated parameter is `Any`, which silently turns the checks off for every value that passes through it, and a missing return type hides whether a function can return `None`.

## Don't

```python
def get_by_code(self, code):
    row = self._session.get(CouponRow, code)
    return _to_coupon(row) if row else None
```

## Do

```python
def get_by_code(self, code: str) -> Coupon | None:
    row = self._session.get(CouponRow, code)
    return _to_coupon(row) if row else None
```
