---
id: api/validate-input-at-boundary
title: Validate request input with a schema at the API boundary
severity: must
languages: [python, typescript, java]
paths: ["**/api/**", "**/routes/**"]
---

HTTP handlers read request input only through the service's schema, which validates it first. Request input is everything the client sends: the body, the query string, path parameters, form fields and headers.

- Python (FastAPI): a pydantic model or a typed parameter in the handler's signature (`body: RefundRequest`, `order_id: int`).
- TypeScript (Express): `schema.parse(...)` or `safeParse(...)` with a schema from `src/schemas.ts` on `req.body`, `req.query` or `req.params`, before any field is read.
- Java (Spring): a `@Valid @RequestBody` DTO with constraint annotations; typed `@PathVariable` and `@RequestParam` parameters.

This breaks the rule: reading fields from raw input, for example `await request.json()`, `request.query_params[...]`, `req.body.couponCode`, `req.query.page`, `req.params.cartId` without a schema, `Number(req.query.limit)`, or a `@RequestBody Map<String, Object>`.

This doesn't break the rule: values our own middleware puts on the request after authentication (`req.user` in Express, `request.state.user` in FastAPI), which are not client input; and using fields of the object a schema returned.

## Why

Unvalidated input reaches the business code with the wrong type, missing fields or hostile values, and every handler then checks (or forgets to check) in its own way. One schema at the boundary gives one clear 400 error and typed data after it.

## Don't

```typescript
router.post("/carts/:cartId/coupon", async (req, res) => {
  const code = req.body.code;
  res.json(await carts.applyCoupon(req.params.cartId, code));
});
```

## Do

```typescript
router.post("/carts/:cartId/coupon", async (req, res) => {
  const { cartId } = cartParamsSchema.parse(req.params);
  const { code } = applyCouponSchema.parse(req.body);
  res.json(await carts.applyCoupon(cartId, code));
});
```
