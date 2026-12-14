---
id: errors/no-swallowed-errors
title: Never swallow a caught error
severity: must
languages: [python, typescript, javascript, java]
---

A caught error must not disappear. Every `except` block, `catch` block and `.catch(...)` handler does at least one of these:

- raises or throws again: the same error, or a new one (a domain error, with the original as its cause or `from None`);
- passes it on to the framework's error handler, as `next(err)` does in Express;
- logs the error at warning level or higher **with the error object** (`exc_info=exc` in Python, the exception as the last SLF4J argument in Java, `{ err }` in TypeScript) and then continues with a deliberate fallback;
- returns an explicit failure result that the caller has to look at, such as `RefundResult.failed("payout_failed")` or `{ ok: false, error }`.

Swallowing means: an empty block; a block with only `pass`, `continue` or a comment; returning `None`, `null`, `undefined`, an empty `Optional`, an empty list or another default value without logging the error; and logging only at debug or info level or without the error object.

## Why

A swallowed error makes a failure look like success: a refund that was never paid out, or a coupon that silently didn't apply. Nobody is alerted and the cause can't be found later.

## Don't

```python
try:
    self._http.post("/messages", json=message)
except httpx.HTTPError:
    pass
```

```typescript
await reservations.release(cartId).catch(() => {});
```

## Do

```python
try:
    self._http.post("/messages", json=message)
except httpx.HTTPError as exc:
    logger.warning("message not sent", extra={"order_id": order_id}, exc_info=exc)
    raise NotificationFailed(order_id) from exc
```

```typescript
await reservations.release(cartId).catch((err) => {
  logger.warn("reservation not released", { cartId, err });
  throw err;
});
```
