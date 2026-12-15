---
id: py-arch/imports-point-down
title: Import only from your own layer or the layers below
severity: must
languages: [python]
paths: ["**/app/**"]
---

The modules of a Python service under `app/` form layers, and a module imports only from its own layer or a layer below it. From top to bottom:

1. entry points: `app.main` and the commands in `app.cli`;
2. HTTP endpoints: `app.api`;
3. use cases: `app.services`;
4. adapters: `app.repositories` (the database) and `app.clients` (other services);
5. foundations: the other modules directly in `app/`, such as `app.models`, `app.errors`, `app.schemas`, `app.db` and `app.settings`.

This breaks the rule:

- an `import` or `from ... import` of a higher layer, for example a service importing from `app.api`, a repository or client importing from `app.services`, or a foundation module such as `app.models` importing from `app.repositories`;
- a repository importing a client, or a client importing a repository: the two kinds of adapters don't depend on each other.

This doesn't break the rule:

- importing from any lower layer, not only the next one: `app.api` imports repositories and clients to build its services, and a command in `app.cli` opens sessions from `app.db`;
- importing from `app.db` (table classes, `SessionLocal`) in any layer: this rule judges only the direction of imports, not which code may query the database;
- imports within the same layer, such as `app.db` importing `app.settings` or `app.schemas` importing `app.models`;
- imports of the standard library and of third-party packages (`fastapi`, `sqlalchemy`, `httpx`, `pydantic`).

## Why

An import that points up creates import cycles and ties low-level code to HTTP or to one use case: a client that imports a service can't be used by a command or a job without pulling in the use cases and their dependencies. When imports point down, each layer can be tested on its own and changed without touching the layers below it.

## Don't

```python
# app/clients/notifications.py
from app.services.receipts import format_amount
```

## Do

```python
# app/clients/notifications.py
from app.formatting import format_amount  # moved down from app.services.receipts
```
