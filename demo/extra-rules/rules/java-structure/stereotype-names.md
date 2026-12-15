---
id: java-structure/stereotype-names
title: Spring beans are named and placed by their role
severity: should
languages: [java]
---

A bean's Spring annotation, the end of its class name and its package match:

- `@RestController`: name ends in `Controller`, package `api`;
- `@Service`: name ends in `Service`, package `service`;
- `@Repository`: name ends in `Repository`, package `repository`;
- a `@Component` that calls another system over HTTP: name ends in `Client`, package `client`.

This breaks the rule:

- one of these annotations on a class in another package, such as a `@Service` in `client` or a `@Repository` in `service`;
- a name that doesn't end in the role, such as `@Service class RefundManager`, `@Repository class RefundDao` or `@RestController class RefundResource`;
- a class named `...Controller`, `...Service`, `...Repository` or `...Client` without the matching annotation.

This doesn't break the rule: other `@Component` classes, which are named after their job and may have a package of their own (`export.CreditNoteCsvExporter`); the `@RestControllerAdvice` class `ApiExceptionHandler` in `api`; the `@SpringBootApplication` class in the root package; `@ConfigurationProperties` records in `config`; records, enums and exceptions, including those nested in a bean (`PaymentGatewayClient.GatewayException`, `LedgerBookingService.BookingResult`); and what a bean does inside its methods, which is not part of this rule.

## Why

When the role is in the name and the package, a reader knows what a class is for before opening it, a reviewer sees at once when a class sits in the wrong layer, and rules scoped to a package (`repository`, `service`, `api`) reach the classes they mean.

## Don't

```java
package com.shop.billing.service;

@Repository
public class RefundStore {
}
```

## Do

```java
package com.shop.billing.repository;

@Repository
public class RefundRepository {
}
```
