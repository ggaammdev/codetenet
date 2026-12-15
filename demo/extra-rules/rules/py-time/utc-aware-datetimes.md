---
id: py-time/utc-aware-datetimes
title: Create datetimes timezone-aware, in UTC
severity: must
languages: [python]
---

Every datetime our code creates is timezone-aware and in UTC. Take the current time with `datetime.now(UTC)` (`UTC` imported from `datetime`), and give a datetime built from parts `tzinfo=UTC`.

This breaks the rule:

- `datetime.now()` or `datetime.today()` without a time zone;
- `datetime.utcnow()` and `datetime.utcfromtimestamp(...)`, which return naive datetimes even though the time is UTC;
- `datetime(...)` built from parts without `tzinfo=UTC`, and `datetime.fromtimestamp(...)` without `tz=UTC`.

This doesn't break the rule:

- `datetime.now(UTC)` and `datetime.now(timezone.utc)`;
- a `now: datetime` that the caller passes in, and datetimes read from the database or from our own objects (`order.paid_at`, `coupon.expires_at`), which hold UTC;
- arithmetic and comparisons on such datetimes, such as `order.paid_at + window`, `datetime.now(UTC) - order.paid_at` or `coupon.expires_at <= now`, and `timedelta(...)` values;
- type annotations and declarations of fields and columns as `datetime` (`created_at: Mapped[datetime]`, `expires_at: datetime | None`): the rule is about how datetime values are created, not how they are declared or stored.

## Why

A naive datetime has no time zone, so the same value means a different moment on a developer's laptop, on a server and in the database. Python also refuses to compare or subtract a naive and an aware datetime, so mixing them fails at runtime, often in only one code path. Creating every datetime in UTC keeps them comparable; local time is for display only.

## Don't

```python
created_at = datetime.now()
expires_at = datetime.utcnow() + timedelta(days=14)
```

## Do

```python
created_at = datetime.now(UTC)
expires_at = datetime.now(UTC) + timedelta(days=14)
```
