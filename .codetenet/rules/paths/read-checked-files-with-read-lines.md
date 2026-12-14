---
id: paths/read-checked-files-with-read-lines
title: Read the files being checked with read_lines
severity: should
languages: [python]
paths: ["src/codetenet/**"]
exclude: ["src/codetenet/change/files.py"]
---

Read the developer's files that are being checked, the ones whose line numbers end up in findings, only through `codetenet.change.files.read_lines`. Don't read them with `read_text()`, `open()`, `readlines()` or `splitlines()`. Files that CodeTenet reads for its own purposes, such as rule files, `.codetenet/config.toml` and the JSON files of a run folder, are not checked files and may be read with `read_text(encoding="utf-8")`.

## Why

`read_lines` numbers lines exactly as git does: it splits at `\n` only, removes a `\r` before it and replaces invalid UTF-8. Line numbers then match the diff on every system. `splitlines()` also splits at form feeds and other separators, and `read_text()` fails on a file that isn't valid UTF-8.

## Don't

```python
lines = (run.root / answer.file).read_text(encoding="utf-8").splitlines()
```

## Do

```python
lines = read_lines(run.root / answer.file)
```
