---
id: ts-config/env-only-in-config
title: Read environment variables only in config.ts
severity: should
languages: [typescript]
exclude: ["**/config.ts"]
---

Only `src/config.ts` reads environment variables. It reads each one once at start-up, converts it to its type (`readNumber(...)`), applies the local development default and exposes it as a typed field of `config`. Every other module imports `config` and reads its fields (`config.paymentsUrl`, `config.httpTimeoutMs`).

This breaks the rule: `process.env.NAME`, `process.env[name]` or destructuring `process.env` (`const { PORT } = process.env`) in any module other than `src/config.ts`, including in default parameter values and in checks such as `process.env.NODE_ENV === "production"`.

This doesn't break the rule:

- reading fields of `config`, also as a default parameter value (`baseUrl: string = config.paymentsUrl`);
- other members of `process`, such as `process.stderr.write(...)` in the logger, and `require.main === module` in the entry point;
- string and number literals written in the code, addresses included: this rule is only about where the environment is read, not about which values belong in configuration.

## Why

When modules read `process.env` themselves, the same variable gets parsed in different ways (a string where a number is meant, a different default), a missing variable turns up as `undefined` in the middle of a request, and nobody can list the settings the service needs. `config.ts` is that list, and it fails at start-up when a value is wrong.

## Don't

```ts
export class PaymentsClient {
  constructor(private readonly baseUrl: string = process.env.PAYMENTS_URL ?? "") {}
}
```

## Do

```ts
export class PaymentsClient {
  constructor(private readonly baseUrl: string = config.paymentsUrl) {}
}
```
