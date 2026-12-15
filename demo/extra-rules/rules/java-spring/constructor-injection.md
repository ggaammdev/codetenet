---
id: java-spring/constructor-injection
title: Spring beans get their dependencies through the constructor
severity: should
languages: [java]
exclude: ["**/src/test/**"]
---

Spring beans (classes annotated `@Service`, `@Component`, `@Repository`, `@RestController` or `@RestControllerAdvice`) receive every dependency as a constructor parameter and keep it in a `private final` field. A bean without dependencies needs no constructor.

This breaks the rule:

- `@Autowired`, `@Inject` or `@Resource` on a field or on a setter;
- a dependency field that is not `final`, or that is assigned outside the constructor;
- looking a bean up in code, for example `applicationContext.getBean(RefundRepository.class)`;
- a bean creating another of our beans with `new`, for example `new InvoiceRepository(jdbc)` or `new LedgerClient(builder, properties)`.

This doesn't break the rule: `private static final` constants and the class's `Logger`; fields that the constructor builds from an injected value, such as `this.http = builder.clone().baseUrl(...).build()`; parameters of `@Bean` methods in the application class; library objects created for one call, such as `new GeneratedKeyHolder()`, `new PrintWriter(out)` or `new SimpleClientHttpRequestFactory()`; and records, exceptions and other objects that are not beans, created with `new` or a factory method. Which dependencies a bean takes is not part of this rule, only how it receives them.

## Why

Constructor injection shows every dependency in one place, lets a test build the class with plain `new` and fakes, and the `final` fields can't be replaced or left `null` after start-up. Field injection hides the dependencies and needs a Spring context or reflection to test.

## Don't

```java
@Service
public class RefundService {

    @Autowired
    private RefundRepository refundRepository;

    @Autowired
    private PaymentGatewayClient gateway;
}
```

## Do

```java
private final RefundRepository refundRepository;
private final PaymentGatewayClient gateway;

public RefundService(RefundRepository refundRepository, PaymentGatewayClient gateway) {
    this.refundRepository = refundRepository;
    this.gateway = gateway;
}
```
