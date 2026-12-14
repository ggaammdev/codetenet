---
id: typescript/no-explicit-any
title: No explicit any type
severity: must
languages: [typescript]
pattern: '(?:[:<,|]|\bas)\s*any\b'
---

Don't write the type `any`. Give the value a real type, or use `unknown` and narrow it, for example by parsing it with a schema from `src/schemas.ts`.

## Why

`any` switches off type checking for the value and for everything it touches, so mistakes reach production instead of failing the build. `unknown` keeps the checks: the value can't be used until it has been narrowed.

## Don't

```typescript
async function readPayment(response: Response): Promise<any> {
  const body: any = await response.json();
  return body as any;
}
```

## Do

```typescript
async function readPayment(response: Response): Promise<PaymentResult> {
  const body: unknown = await response.json();
  return paymentResultSchema.parse(body);
}
```
