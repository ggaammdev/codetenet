---
id: skills/no-git-or-script-tools
title: Skills never allow git, scripts or text-processing commands
severity: must
paths: ["plugin/skills/**"]
pattern: 'Bash\((\*|(git|python3?|py|pip|node|bash|sh|jq|grep|rg|sed|awk|wc)\b)'
---

A skill's `allowed-tools` lets Bash run only the commands the skill needs to drive the engine, such as `Bash(codetenet *)`. It never allows all of Bash, git, an interpreter (`python`, `node`, `bash`, `sh`) or a text-processing command (`jq`, `grep`, `sed`, `awk`, `wc` and the like).

## Why

With git the skill could find the change itself, and with a script or text tool it could parse, filter or count results itself. That is the engine's work: other tools and models must get the same behaviour from the same `codetenet` commands.

## Don't

```yaml
allowed-tools:
  - Bash(codetenet *)
  - Bash(git diff *)
  - Bash(jq *)
  - Read
```

## Do

```yaml
allowed-tools:
  - Bash(codetenet *)
  - Read
  - Write
  - Agent
```
