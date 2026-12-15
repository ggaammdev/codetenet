---
id: ts-modules/named-exports-only
title: Export by name, never with export default
severity: should
languages: [typescript]
---

Every module shares what it exports by name: `export function`, `export class`, `export const`, `export interface` and `export type`. Importers then use the declared name (`import { CartService } from "../services/cartService"`).

This breaks the rule:

- `export default` of anything: a class, a function, a router, an object or a value;
- `export =`, and assigning to `module.exports` or `exports.name`.

This doesn't break the rule: importing the default export of a third-party package that offers only that (`import express from "express"`, `import payproviderWebhooks from "payprovider-webhooks"`), since the package decides how it exports; named re-exports (`export { cartRouter } from "./cart"`); and `require.main === module` in the entry point, which exports nothing.

## Why

A default export has no name of its own, so each importer picks one, and the same class turns up as `CheckoutService`, `Service` and `checkout` across the code base. Searches and renames miss some of them, and editors can't add the import reliably. A named export keeps one name from the declaration to every use.

## Don't

```ts
export default class CheckoutService {
  constructor(private readonly carts: CartService) {}
}
```

## Do

```ts
export class CheckoutService {
  constructor(private readonly carts: CartService) {}
}
```
