---
id: paths/posix-relative-paths
title: Turn relative paths into text with as_posix(), never str()
severity: must
languages: [python]
paths: ["src/codetenet/**", "scripts/**"]
pattern: '(str\(|\{)[\w.()]*?\.relative_to\([^()]*\)(?=[)}!:])'
---

When a relative path becomes text, for a report, a message, JSON or a match against a rule's globs, write it with `.as_posix()`. Never pass the `Path` to `str()` or put it straight into an f-string.

## Why

On Windows `str()` gives backslashes, so reports would differ between systems and globs such as `src/**` would stop matching.

## Don't

```python
where = str(path.relative_to(root))
```

```python
problems.append(f"{path.relative_to(rules_dir)}: {error}")
```

## Do

```python
where = path.relative_to(root).as_posix()
```

```python
problems.append(f"{path.relative_to(rules_dir).as_posix()}: {error}")
```
