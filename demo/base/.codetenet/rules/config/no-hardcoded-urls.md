---
id: config/no-hardcoded-urls
title: Service and API addresses come from configuration
severity: should
languages: [python, typescript, javascript, java]
exclude: ["**/tests/**", "**/src/test/**", "**/*.test.ts"]
---

Addresses of other services and external APIs are read from configuration: `get_settings()` in Python (`app/settings.py`), `config` in TypeScript (`src/config.ts`), and `BillingProperties` in Java (filled from `application.yml`). Code never contains them as literals.

A hard-coded address is a string literal with a scheme and host (`http://...`, `https://...`) or a `host:port`, anywhere outside the configuration modules.

Not hard-coded addresses: the configuration modules themselves (`settings.py`, `config.ts`, `*Properties.java`, `application.yml`), including the local development defaults written there; paths of this service's own routes (`"/orders/{order_id}/refunds"`); paths that are appended to a configured base address (`f"{settings.payments_base_url}/refunds"`, `"/v1/refunds"` on a client built with a configured base URL); and links to documentation in comments.

## Why

Addresses differ between local development, staging and production. A literal in code points every environment at the same place, often production, and changing it needs a release.

## Don't

```python
NOTIFICATIONS_URL = "https://notifications.shop.example/v1/messages"
```

## Do

```python
response = self._http.post(f"{settings.notifications_base_url}/v1/messages", json=message)
```
