---
id: py-logging/module-logger
title: Log through the module's own logger
severity: should
languages: [python]
---

A module that writes log records creates its logger once, at module level after the imports, as `logger = logging.getLogger(__name__)`, and every log call in the module goes through it: `logger.info(...)`, `logger.warning(...)`, `logger.error(...)`.

This breaks the rule:

- logging through the root logger: `logging.info(...)`, `logging.warning(...)`, `logging.error(...)`, `logging.exception(...)`, or `logging.getLogger()` without a name;
- the module's own logger created with a fixed name (`logging.getLogger("orders")`, `logging.getLogger("app.services.refunds")`) or kept under another variable name (`log`, `_logger`, `LOGGER`);
- creating a logger inside a function or method to log the module's own messages.

This doesn't break the rule:

- getting another library's logger by its name in order to configure it, such as `logging.getLogger("httpx").setLevel(logging.WARNING)`, or `access_logger = logging.getLogger(ACCESS_LOGGER)` followed by `access_logger.addFilter(...)`;
- the logging setup itself: `logging.basicConfig(...)`, handlers, formatters, filter classes (`class HealthCheckFilter(logging.Filter)`) and level constants such as `logging.WARNING`;
- modules that log nothing and so have no logger;
- `print()`, and what a log call contains (its message, level and fields): this rule judges only which logger a call goes through.

## Why

A logger named after its module puts the module path into every record, so operators can see where a message came from and raise or lower the level of one module without touching the rest. The root logger carries no such name, and a fixed name goes stale when the module is moved or renamed.

## Don't

```python
log = logging.getLogger("payments")

log.error("void failed", extra={"payment_id": payment_id}, exc_info=exc)
logging.warning("payment state unknown", extra={"refund_id": refund.id})
```

## Do

```python
logger = logging.getLogger(__name__)

logger.error("void failed", extra={"payment_id": payment_id}, exc_info=exc)
logger.warning("payment state unknown", extra={"refund_id": refund.id})
```
