---
id: logging/no-personal-data
title: No personal data in logs
severity: must
languages: [python, typescript, javascript, java]
---

Log messages and log fields never contain personal data of customers. Identify customers by their internal ID instead.

Personal data means: email addresses, names, phone numbers, postal, shipping and billing addresses, full card numbers, IBANs and other bank account numbers, IP addresses, dates of birth, passwords and access tokens; and whole objects that carry any of these, such as a customer, user or address object, or a whole request body or set of headers.

Not personal data: internal IDs (customer ID, order ID, invoice ID, refund ID, cart ID), amounts, currencies, SKUs, counts, status values, coupon codes, country codes, and the last four digits of a card.

This applies to every logging call: Python `logger`, Java SLF4J `log`, TypeScript `logger` and `console`.

## Why

Logs are copied to many systems, kept for a long time and read by many people. Personal data in them breaks the GDPR and our customer contracts, and can't be deleted on request.

## Don't

```python
logger.info("refund requested by %s", customer.email)
```

```java
log.info("Invoice {} sent to {}", invoice.id(), invoice.billingAddress());
```

## Do

```python
logger.info("refund requested", extra={"customer_id": customer.id})
```

```java
log.info("Invoice {} sent to customer {}", invoice.id(), invoice.customerId());
```
