---
id: python/no-print
title: Use the logger, never print
severity: must
languages: [python]
exclude: ["**/tests/**"]
pattern: '(?<![\w.])print\('
---

Write output through the module's `logger` (`logging.getLogger(__name__)`), never with the built-in `print()`.

## Why

`print()` writes to standard output, which our services don't collect: the text is lost in production, has no level, no timestamp and no order or request ID, and can't be searched. Methods of our own that merely have "print" in their name (for example `print_return_label()`) are not the built-in `print()` and are fine.

## Don't

```python
print(f"order {order.id} cancelled")
```

## Do

```python
logger.info("order cancelled", extra={"order_id": order.id})
```
