"""The example workflow of docs/shared-rules.md loads as YAML with its keys."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / "docs" / "examples" / "update-rules.yml"


def test_update_rules_example_is_a_workflow_that_syncs_and_opens_a_pr() -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    # YAML 1.1 reads the key `on` as the boolean true.
    triggers = workflow.get("on", workflow.get(True))
    assert set(triggers) == {"schedule", "workflow_dispatch"}
    assert triggers["schedule"][0]["cron"]
    assert workflow["permissions"] == {"contents": "write", "pull-requests": "write"}

    steps = [step for job in workflow["jobs"].values() for step in job["steps"]]
    commands = "\n".join(step.get("run", "") for step in steps)
    assert "codetenet rules sync --update" in commands
    assert "gh pr create" in commands
    secrets = [str(step.get("env", {})) for step in steps]
    assert any("secrets.CODETENET_RULES_TOKEN" in env for env in secrets)
    for step in steps:
        if "uses" in step:
            assert re.fullmatch(r"[\w.-]+/[\w.-]+@v\d+\.\d+\.\d+", step["uses"])
