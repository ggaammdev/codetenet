---
id: arch/ai-findings-via-verify
title: AI findings reach a report only through checking/verify.py
severity: must
languages: [python]
paths: ["src/codetenet/**"]
exclude: ["src/codetenet/checking/verify.py"]
---

Only `checking/verify.py` turns the AI's answers, the `findings-NNN.json` files of a run folder, into findings. Engine code anywhere else never creates a `Finding` with `source="ai"`, never converts answers into findings, and never puts answers or AI findings into a `Report` or `report.json` except by calling `verify_run`. Reading and validating the answer files into raw `Answer` objects, as `checking/answers.py` does, is fine.

## Why

`verify.py` applies the safeguards against false alarms: a finding's rule and file must have been in its batch, and its quote must be in the file near the stated line, on a changed line. Any other path into a report would skip them, and a finding the AI made up would reach the developer.

## Don't

```python
for answer in load_answers(run, batch):
    rule = run.rules[answer.rule_id]
    findings.append(
        Finding(**asdict(answer), title=rule.title, severity=rule.severity, source="ai")
    )
report = make_report(scope, apply_allowed_exceptions(run.root, findings))
```

## Do

```python
report = verify_run(Path(args.run_dir))
```
