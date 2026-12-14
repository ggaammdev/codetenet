---
id: errors/no-silent-fallback
title: Never turn an error into an empty or default result
severity: must
languages: [python]
paths: ["src/codetenet/**"]
---

An `except` block either raises, usually a `CodeTenetError` that says what to do, chained with `from error`, or handles the error in a way the user sees, such as a problem listed or a drop counted in the report. It never returns or assigns an empty list, `None`, `False` or another default that looks like a normal result.

Catching an error to raise a clearer one, or to collect it as a reported problem (as `rules lint` collects the problems of each rule file), is fine.

## Why

In CodeTenet an empty result means "no violations found". A failure hidden behind an empty result looks exactly like a clean check, so a broken rule file, run folder or git command would let violations through without anyone noticing.

## Don't

```python
try:
    answers = json.loads(path.read_text(encoding="utf-8"))
except json.JSONDecodeError:
    answers = []
```

## Do

```python
try:
    answers = json.loads(path.read_text(encoding="utf-8"))
except json.JSONDecodeError as error:
    raise CodeTenetError(
        f"{path} is not valid JSON ({error}). Answer the batch again in its "
        "answer format, then run codetenet verify again."
    ) from error
```
