---
id: java-spring/transactional-writes
title: Service methods that write to the database are @Transactional
severity: must
languages: [java]
paths: ["**/service/**"]
---

A public method of a `@Service` class that writes to our database carries `@Transactional` (from `org.springframework.transaction.annotation`), so that all its writes succeed or fail together. Writing means calling a repository method that inserts, updates or deletes rows (`insert(...)`, `updateStatus(...)`, `markPaid(...)`, `markFailed(...)`, `set...(...)`), directly or through a private method of the same class.

This breaks the rule:

- a public service method that writes without `@Transactional` on the method or on its class;
- `@Transactional(readOnly = true)` on a method that writes.

This doesn't break the rule: methods that only read (`get(...)`, `overdue()`, lookups, sums and counts); methods that only call another system over HTTP through a client, such as booking invoices in the ledger service with `LedgerClient`, which writes nothing to our database; private methods that write and are called from a `@Transactional` method of the same class; and a public method that writes only by calling another service's `@Transactional` method.

## Why

Without a transaction, a method that writes twice can fail halfway: the invoice is marked paid but the payment is not recorded, and the data contradicts itself. `@Transactional` on the public service method makes the whole operation one unit. Spring applies it only to public methods called from outside the class, so that is where it goes.

## Don't

```java
public Invoice markPaid(long id) {
    Invoice invoice = get(id);
    invoiceRepository.updateStatus(id, Invoice.Status.PAID);
    paymentRepository.insert(invoice.paymentId(), invoice.totalCents());
    return invoice.withStatus(Invoice.Status.PAID);
}
```

## Do

```java
@Transactional
public Invoice markPaid(long id) {
    Invoice invoice = get(id);
    invoiceRepository.updateStatus(id, Invoice.Status.PAID);
    paymentRepository.insert(invoice.paymentId(), invoice.totalCents());
    return invoice.withStatus(Invoice.Status.PAID);
}
```
