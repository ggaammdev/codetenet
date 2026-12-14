---
id: java/no-system-out
title: Log through SLF4J, not System.out or System.err
severity: must
languages: [java]
exclude: ["**/src/test/**"]
pattern: 'System\.(out|err)\.print'
---

Write log output through the class's SLF4J `Logger`, never through `System.out` or `System.err`.

## Why

Console output bypasses log levels, formatting and log shipping, so it is lost in production and can't be tied to a request. Writing to a `PrintWriter` or another stream that our code opened on purpose (for example a CSV file) is not console output and is fine.

## Don't

```java
System.out.println("Invoice " + invoice.id() + " paid");
System.err.println("Ledger call failed: " + e.getMessage());
```

## Do

```java
log.info("Invoice {} paid", invoice.id());
log.error("Ledger call failed for invoice {}", invoice.id(), e);
```
