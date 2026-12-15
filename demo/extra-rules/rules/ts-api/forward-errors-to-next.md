---
id: ts-api/forward-errors-to-next
title: Route handlers pass every error to next
severity: must
languages: [typescript]
paths: ["**/routes/**"]
---

Every Express route handler in `src/routes/` hands its errors to Express, whose error handler (`errorHandler` in `src/errors.ts`) turns them into responses:

- an `async` handler puts its whole body, every `await` included, inside `try { ... } catch (err) { next(err); }`;
- a handler that uses a promise chain ends the chain with `.catch(next)`;
- a handler that validates with `safeParse` passes a failure on with `next(result.error)` and returns.

This breaks the rule:

- an `async` handler without `try` and `catch`, or with an `await` outside the `try` block: Express 4 doesn't catch a rejected promise, so the request hangs and the error is never handled;
- a promise chain in a handler that doesn't end with `.catch(next)`;
- a `catch` block that answers the request itself (`res.status(500).json(...)`) instead of calling `next(err)`.

This doesn't break the rule: choosing the status code of a response from the service's result inside the `try` block (`res.status(result.status === "paid" ? 201 : 402)`), which is not error handling; the `router.use(...)` middleware calls; and helper functions outside the handlers.

## Why

Express 4 only sees errors that are thrown synchronously or passed to `next`. A rejected promise in an async handler is lost: the client waits until it times out, and the error never reaches the log. Passing errors to `next` also keeps one place, `errorHandler`, that maps errors to status codes, so a `NotFoundError` is a 404 on every route.

## Don't

```ts
router.get("/carts/:cartId", async (req, res) => {
  const { cartId } = cartParamsSchema.parse(req.params);
  res.json({ cart: await carts.getCart(cartId, req.user) });
});
```

## Do

```ts
router.get("/carts/:cartId", async (req, res, next) => {
  try {
    const { cartId } = cartParamsSchema.parse(req.params);
    res.json({ cart: await carts.getCart(cartId, req.user) });
  } catch (err) {
    next(err);
  }
});
```
