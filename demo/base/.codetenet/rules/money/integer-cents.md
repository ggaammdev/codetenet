---
id: money/integer-cents
title: Money is an integer number of cents
severity: must
languages: [python, typescript, javascript, java]
exclude: ["**/tests/**", "**/src/test/**"]
---

Money amounts (prices, subtotals, totals, discounts, refunds, fees, taxes and balances) are whole numbers of the smallest currency unit, and their names end in `_cents` or `Cents`: `int` in Python, a whole `number` in TypeScript, `long` in Java. Never store, pass, send or compare money as a floating-point value.

This breaks the rule:

- a money variable, field, parameter or return type declared as `float` (Python), `double`, `float`, `Double` or `Float` (Java);
- converting cents to a fractional amount for anything other than display, for example `amount_cents / 100` or `totalCents / 100.0` that is then stored, compared, returned or sent to another service;
- money written as a decimal literal, such as `19.99` or `1000.0`, and `float(...)`, `parseFloat(...)` or `Double.parseDouble(...)` on an amount;
- a calculation on money whose result is not turned back into an integer in the same expression: `subtotal_cents * percent / 100` without `round(...)` in Python, without `Math.round(...)` in TypeScript or Java.

This doesn't break the rule: rates and percentages, which may be fractional (`tax_rate = 0.19`, `percentOff`); quantities, weights and durations; a calculation that applies a rate and rounds straight back to whole cents (`round(subtotal_cents * percent_off / 100)`, `Math.round(netCents * taxRate)`); and turning cents into text for display inside a formatting function (`(cents / 100).toFixed(2)`).

## Why

Floating-point numbers can't represent most decimal amounts exactly. Sums drift by a cent, refunds don't match payments, and ledgers stop balancing. Whole cents add up exactly.

## Don't

```python
price: float = 19.99
refund_amount = order.total_cents / 100
```

```java
double refundAmount = invoice.totalCents() / 100.0;
```

## Do

```python
price_cents: int = 1999
discount_cents = round(order.subtotal_cents * coupon.percent_off / 100)
```

```java
long refundCents = invoice.totalCents();
```
