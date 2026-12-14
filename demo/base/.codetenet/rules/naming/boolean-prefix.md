---
id: naming/boolean-prefix
title: Boolean names start with is, has, can, should, was or needs
severity: should
languages: [python, typescript, javascript, java]
---

Every boolean name that our code declares starts with one of these prefixes: `is`, `has`, `can`, `should`, `was` or `needs`. In Python that is `is_paid`, `has_coupon`; in TypeScript and Java `isPaid`, `hasCoupon`.

The rule covers local variables, parameters, fields and properties (including dataclass fields, record components, interface and DTO fields) and functions or methods that return a boolean.

The rule doesn't cover: names of values that are not booleans, even when they sound like one (a datetime `refundable_until`, a list `unavailable`, a timestamp `paidAt`); keys of payloads from other systems that we only read (`event["captured"]`); and names fixed by a framework or library we implement or call (`isEmpty()`, `equals()`).

## Why

A prefix makes a condition read as a question (`if is_refundable`) and tells the reader the type without looking it up. Names such as `valid`, `active` or `refundable` are just as often a value, a list or a function that does something.

## Don't

```python
def refundable(order: Order) -> bool:
    expired = order.paid_at < cutoff
```

```java
boolean paid = invoice.status() == InvoiceStatus.PAID;
```

## Do

```python
def is_refundable(order: Order) -> bool:
    is_expired = order.paid_at < cutoff
```

```java
boolean isPaid = invoice.status() == InvoiceStatus.PAID;
```
