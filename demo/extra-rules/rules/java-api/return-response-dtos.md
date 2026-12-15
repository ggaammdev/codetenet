---
id: java-api/return-response-dtos
title: Controllers return response records, never domain objects
severity: must
languages: [java]
paths: ["**/api/**"]
---

Methods of a `@RestController` return a response record from the `api.dto` package (`InvoiceResponse`, `RefundResponse`), a list of them, or a `ResponseEntity` whose body is one. The record is made from the domain object with its static `from(...)` method and holds only the fields the API shows.

This breaks the rule:

- a controller method that returns a domain type (`Invoice`, `Refund`, `InvoiceLine`) or a list of them, directly or as the body of a `ResponseEntity`;
- a controller method that returns a client's type (`GatewayPayout`) or a database row;
- a response body put together from a domain object as a `Map`, for example `Map.of("id", refund.id(), "status", refund.status())`.

This doesn't break the rule: using domain objects inside a controller method, in local variables, in conditions or as the argument of `RefundResponse.from(...)`; choosing the status with `ResponseEntity.status(...)` or `ResponseEntity.created(...)` around a response record; throwing an exception, including `ResponseStatusException`; the error bodies of the `@RestControllerAdvice` exception handler (`Map.of("error", e.getMessage())`), which hold no domain object; and the parameters of a controller method, which are about what it takes in, not what it returns.

## Why

A domain object returned as JSON publishes every field it has, including ones the client must not see (the customer's email, the payment ID), and ties the API to the domain: renaming a field in the domain silently breaks the clients. A response record is the API's contract and changes only on purpose.

## Don't

```java
@GetMapping("/{invoiceId}")
public Invoice get(@PathVariable long invoiceId) {
    return invoiceService.get(invoiceId);
}
```

## Do

```java
@GetMapping("/{invoiceId}")
public InvoiceResponse get(@PathVariable long invoiceId) {
    return InvoiceResponse.from(invoiceService.get(invoiceId));
}
```
