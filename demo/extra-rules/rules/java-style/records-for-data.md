---
id: java-style/records-for-data
title: Domain, API and configuration types are records
severity: should
languages: [java]
paths: ["**/domain/**", "**/api/dto/**", "**/config/**"]
---

Every type we declare to carry data in the `domain`, `api.dto` and `config` packages is a Java record: domain types (`Invoice`, `Refund`), request and response bodies (`RefundRequest`, `RefundResponse`) and configuration properties (`BillingProperties`). A change of state returns a new record, for example from a `withStatus(...)` method.

This breaks the rule:

- a class with data fields and hand-written getters, setters, `equals`, `hashCode` or a builder;
- Lombok's `@Data`, `@Value`, `@Getter`, `@Setter` or `@Builder` on a type;
- a method that changes a data object in place, such as a setter, instead of returning a new record.

This doesn't break the rule: enums, including a `Status` enum nested in a record; records nested in a record (`CreateInvoiceRequest.Line`); records with extra methods (`totalCents()`, `isOverdue(...)`, `vatRate(...)`), static factories (`from(...)`) or `with...` methods that return a new record; a compact constructor that validates its input or copies a list (`lines = List.copyOf(lines)`); record components of any type, including `boolean`, `List` and `Map`; and constraint annotations on record components (`@Positive`, `@NotBlank`).

## Why

Records are immutable, short, and get correct `equals`, `hashCode` and `toString` for free. A data object that can be changed in place can be changed by any code that holds a reference to it, and bugs from shared mutable state are hard to find.

## Don't

```java
public class Refund {
    private long id;
    private long amountCents;
    private Status status;

    public void setStatus(Status status) {
        this.status = status;
    }
}
```

## Do

```java
public record Refund(long id, long invoiceId, long amountCents, Status status, Instant createdAt) {

    public Refund withStatus(Status newStatus) {
        return new Refund(id, invoiceId, amountCents, newStatus, createdAt);
    }
}
```
