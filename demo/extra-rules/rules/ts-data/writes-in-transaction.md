---
id: ts-data/writes-in-transaction
title: Several writes in one repository method run in one transaction
severity: must
languages: [typescript]
paths: ["**/repositories/**"]
---

A repository method that sends more than one write statement (`INSERT`, `UPDATE`, `DELETE`) sends all of them inside one `inTransaction(async (client) => { ... })` from `src/db.ts`, each through that `client`.

This breaks the rule:

- two or more write statements in one method sent with `pool.query(...)`, or some sent with `pool.query(...)` and some inside a transaction;
- a write sent with `pool.query(...)` inside an `inTransaction` callback, which runs outside the transaction;
- a loop that sends one write per item with `pool.query(...)`.

This doesn't break the rule: a method that sends exactly one write statement with `pool.query(...)`, even one that sets several columns (`UPDATE carts SET coupon_code = $2, updated_at = now() WHERE id = $1`) or an `INSERT ... ON CONFLICT ... DO UPDATE`, since a single statement is atomic; methods that only read, even with several `SELECT` queries; and the code of `inTransaction` itself in `src/db.ts`.

## Why

If the second write fails, the first one stays: a cart loses its lines but keeps its coupon, or a line changes while the cart's `updated_at` doesn't. In one transaction both writes happen or neither does, and `inTransaction` rolls back when anything throws.

## Don't

```ts
async clear(cartId: string): Promise<void> {
  await pool.query("DELETE FROM cart_lines WHERE cart_id = $1", [cartId]);
  await pool.query("UPDATE carts SET coupon_code = NULL WHERE id = $1", [cartId]);
}
```

## Do

```ts
async clear(cartId: string): Promise<void> {
  await inTransaction(async (client: PoolClient) => {
    await client.query("DELETE FROM cart_lines WHERE cart_id = $1", [cartId]);
    await client.query("UPDATE carts SET coupon_code = NULL WHERE id = $1", [cartId]);
  });
}
```
