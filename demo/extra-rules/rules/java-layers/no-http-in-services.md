---
id: java-layers/no-http-in-services
title: Services don't use HTTP types
severity: should
languages: [java]
paths: ["**/service/**"]
---

Service classes know nothing about HTTP responses. A service reports a missing entity by throwing `NoSuchElementException` and an operation that the current state forbids by throwing `IllegalStateException`; `ApiExceptionHandler` turns these into 404 and 409 responses.

This breaks the rule:

- using `ResponseStatusException`, `HttpStatus`, `ResponseEntity`, `HttpServletRequest` or `HttpServletResponse`, or any other type from `org.springframework.http`, `org.springframework.web.server`, `org.springframework.web.bind` or `jakarta.servlet`, in a service class;
- a service method that builds an HTTP error body, such as `Map.of("error", ...)`.

This doesn't break the rule: request records from `api.dto` taken as method parameters (`CreateInvoiceRequest`, `RefundRequest`); calling a client that talks HTTP (`LedgerClient`, `PaymentGatewayClient`), using its result types (`GatewayPayout`) and catching its own exceptions (`GatewayException`, `LedgerUnavailableException`); returning a result that tells the caller about a failure, such as `BookingResult.failed(...)` or a refund with the status `FAILED`; and `IllegalArgumentException` for an invalid argument.

## Why

A service is called by controllers, jobs and message consumers. HTTP types in it tie the business code to one caller, and a job that calls it gets HTTP errors that mean nothing there. Plain exceptions, mapped to responses in one place, keep the services reusable and the HTTP answers consistent.

## Don't

```java
Refund refund = refundRepository.findById(refundId)
        .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Refund not found"));
if (refund.status() != Refund.Status.PENDING_APPROVAL) {
    throw new ResponseStatusException(HttpStatus.CONFLICT, "Refund is " + refund.status());
}
```

## Do

```java
Refund refund = refundRepository.findById(refundId)
        .orElseThrow(() -> new NoSuchElementException("Refund " + refundId + " not found"));
if (refund.status() != Refund.Status.PENDING_APPROVAL) {
    throw new IllegalStateException("Refund " + refundId + " is " + refund.status());
}
```
