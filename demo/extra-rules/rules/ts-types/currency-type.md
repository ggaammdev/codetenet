---
id: ts-types/currency-type
title: Currency codes have the Currency type, not string
severity: should
languages: [typescript]
---

Every currency code whose type our code declares has the type `Currency` from `src/types.ts` (`"EUR" | "GBP" | "SEK" | "PLN"`). That covers fields of interfaces and object types (domain types, database rows, shapes of other services' requests and responses, events), function and method parameters, variables with a type annotation, and return types.

This breaks the rule: a currency field, parameter, variable or return type declared as `string` (`currency: string`, `convert(amountCents: number, currency: string)`), in any interface, row type, object type or class.

This doesn't break the rule:

- the declaration of `Currency` itself in `src/types.ts`;
- the list of codes inside a validation schema, such as `currency: { enum: ["EUR", "GBP", "SEK", "PLN"] }` in a published JSON Schema in `src/events/`, or a zod `z.enum([...])`: these are schema values, not TypeScript types;
- an object property that copies a value from elsewhere (`currency: cart.currency`, `currency: request.currency`, `currency: result.currency`): only a declared type can break the rule, so a value whose type is inferred, `unknown` or `any` doesn't;
- a currency inside text, such as an error message (`` `product ${sku} is not sold in ${cart.currency}` ``).

## Why

A plain `string` accepts `"eur"`, `"EURO"` or a typo, and the mistake only shows up at the payment provider or as a refund in the wrong currency. With `Currency`, the compiler rejects an unknown code wherever a value is passed on, and adding a currency is one change in `src/types.ts`.

## Don't

```ts
export interface Quote {
  cartId: string;
  totalCents: number;
  currency: string;
}
```

## Do

```ts
import { Currency } from "../types";

export interface Quote {
  cartId: string;
  totalCents: number;
  currency: Currency;
}
```
