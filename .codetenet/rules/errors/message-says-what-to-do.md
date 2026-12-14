---
id: errors/message-says-what-to-do
title: A CodeTenetError message says what to do
severity: must
languages: [python]
paths: ["src/codetenet/**"]
---

Every `CodeTenetError` message says what is wrong and what the user can do about it: a command to run, an option or value to pass, or a file or setting to change. It names the file, rule, reference or setting involved. When a helper function builds the message, judge the whole message the helper produces, not only the part passed to it.

## Why

A `CodeTenetError` is a problem the user can fix, and its message is all they see, often inside Claude Code. A message without a next step leaves them stuck, or leaves Claude to guess the fix.

## Don't

```python
raise CodeTenetError(f"Invalid base: {explicit}")
```

## Do

```python
raise CodeTenetError(
    f"The base reference '{explicit}' was not found. Pass an existing "
    "branch, tag or commit with --base, or run git fetch first."
)
```
