---
id: java-domain/long-ids
title: IDs of our own entities are a primitive long
severity: should
languages: [java]
---

The ID of an entity of our shop (invoice, invoice line, refund, order, customer, billing address, employee) is a primitive `long` wherever it is declared: record components, fields, method parameters, return types, `@PathVariable`s and local variables.

This breaks the rule: such an ID declared as `int`, `Integer`, `Long`, `String` or `UUID`.

This doesn't break the rule: IDs that an outside provider assigns, which keep the type the provider gives them (the payment gateway's `String paymentId` and `String payoutId`); amounts, sums, counts and row numbers, which are not IDs, even when boxed (`Long paidOutCents`, `Long sum` from `queryForObject`, `int updatedInvoices`, `int rowNum`); IDs inside generic types, which Java must box (`List<Long>`); turning an ID into text for output, such as a CSV cell (`Long.toString(rs.getLong("id"))`), a log message, a URI or a reference for another system (`"INV-" + invoice.id()`); and reading a value into a `long` (`keys.getKey().longValue()`, `rs.getLong("id")`, `((Number) value).longValue()`).

## Why

One ID type everywhere means no conversions between layers and no mix-ups: an `int` overflows, a `String` must be parsed and checked in every layer, and a boxed `Long` can be `null`. A record that may be missing is an empty `Optional`, never a `null` ID.

## Don't

```java
public record Refund(String id, Integer invoiceId, long amountCents, Status status, Instant createdAt) {
}

public Optional<Refund> findById(String id) {
    return jdbc.query("SELECT * FROM refunds WHERE id = ?", this::mapRefund, id).stream().findFirst();
}
```

## Do

```java
public record Refund(long id, long invoiceId, long amountCents, Status status, Instant createdAt) {
}

public Optional<Refund> findById(long id) {
    return jdbc.query("SELECT * FROM refunds WHERE id = ?", this::mapRefund, id).stream().findFirst();
}
```
