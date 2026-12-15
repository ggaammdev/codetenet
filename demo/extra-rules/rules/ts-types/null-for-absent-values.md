---
id: ts-types/null-for-absent-values
title: A missing value is null, not an optional field
severity: should
languages: [typescript]
---

In the interfaces and object types that describe data (domain types, database rows, request, response and event shapes, results of services and clients), a field that may have no value is always present and typed `T | null`. A function or method that may find nothing declares the return type `T | null` or `Promise<T | null>`.

This breaks the rule:

- an optional field (`couponCode?: string`) or a field typed `T | undefined` in an interface or object type that describes data;
- a declared return type that uses `undefined` for "nothing found" (`Coupon | undefined`, `Promise<Cart | undefined>`).

This doesn't break the rule:

- optional function and method parameters (`body?: unknown`, `fields?: Fields`) and option objects passed to a constructor, such as `{ cause?: unknown }` for an `Error`;
- `undefined` that the language or a library gives and that is checked or converted on the spot: `result.rows[0]`, `array.find(...)`, `process.env.NAME ?? "default"`, optional chaining (`coupon?.code ?? null`), `body === undefined ? undefined : JSON.stringify(body)`;
- zod schemas that default a missing field to `null` (`z.string().nullable().default(null)`), since the parsed value always has the field;
- `void` and `Promise<void>` return types;
- expressions, callbacks and arrow functions that evaluate to `undefined`: the rule is about declared types only. It covers how a missing value is typed, not when a function may return `null`.

## Why

`JSON.stringify` drops fields whose value is `undefined`, so an optional field silently vanishes from API responses, events and logs, and a reader can't tell "no coupon" from "a sender that doesn't know coupons". A field that is always present, with `null` when empty, keeps the shape fixed, matches the database's `NULL`, and makes every reader handle the empty case.

## Don't

```ts
export interface Cart {
  id: string;
  couponCode?: string;
}

export interface CouponLookup {
  find(code: string): Promise<Coupon | undefined>;
}
```

## Do

```ts
export interface Cart {
  id: string;
  couponCode: string | null;
}

export interface CouponLookup {
  find(code: string): Promise<Coupon | null>;
}
```
