---
id: java-sql/bind-parameters
title: Pass values to SQL as bind parameters
severity: must
languages: [java]
---

Values in SQL statements are passed as `?` bind parameters: as arguments of `JdbcTemplate` (`jdbc.query(sql, mapper, id)`, `jdbc.update(sql, status.name(), id)`) or set on a `PreparedStatement` (`statement.setLong(1, invoiceId)`). The SQL text never contains a value taken from a variable.

This breaks the rule:

- a variable concatenated into SQL text, such as `"... WHERE id = " + id` or `"... status = '" + status + "'"`;
- a value formatted into SQL text with `String.format(...)`, `.formatted(...)` or a `StringBuilder`.

This doesn't break the rule: literals that are part of the SQL text itself, such as `status = 'PAID'`, `status <> 'FAILED'` or `COALESCE(SUM(amount_cents), 0)`; joining constant SQL text, such as `SELECT_INVOICE + " WHERE id = ?"` where `SELECT_INVOICE` is a `static final` text block; the names of generated key columns (`new String[] {"id"}`); and dates, IDs and enum names passed as bind arguments (`from, to.plusDays(1)`, `status.name()`). This rule is only about how values reach the SQL, not about which class runs it.

## Why

A value concatenated into SQL is an injection hole as soon as it can come from a request, and it changes the SQL text on every call, so the database can't reuse the statement. Bind parameters are sent apart from the SQL and are never read as SQL.

## Don't

```java
List<Refund> refunds = jdbc.query(
        "SELECT * FROM refunds WHERE invoice_id = " + invoiceId + " AND status = '" + status + "'",
        this::mapRefund);
```

## Do

```java
List<Refund> refunds = jdbc.query(
        "SELECT * FROM refunds WHERE invoice_id = ? AND status = ?",
        this::mapRefund, invoiceId, status.name());
```
