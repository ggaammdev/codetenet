---
id: general/no-todo-without-ticket
title: Every TODO names a ticket
severity: should
languages: [python, typescript, javascript, java]
pattern: '\b(?:TODO|FIXME)\b(?!\([A-Z][A-Z0-9]+-[0-9]+\))'
---

A `TODO` or `FIXME` comment carries the key of the ticket that tracks it, in parentheses right after the word: `TODO(SHOP-123): ...`.

## Why

A TODO without a ticket is never planned and never done. With the ticket key, the work is visible on the board and the comment can be found from the ticket.

## Don't

```python
# TODO: support partial refunds
```

```typescript
// FIXME remove once the old checkout is gone
```

## Do

```python
# TODO(SHOP-123): support partial refunds
```

```typescript
// FIXME(SHOP-311): remove once the old checkout is gone
```
