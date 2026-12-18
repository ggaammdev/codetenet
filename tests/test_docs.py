"""The docs: the example workflow loads as YAML, and the pages name the real skills."""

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


SKILLS = ROOT / "plugin" / "skills"
SKILLS_PAGE = ROOT / "docs" / "skills.md"
PUBLIC_DOCS = [
    ROOT / "README.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "SECURITY.md",
    *sorted((ROOT / "docs").rglob("*.md")),
]


def test_skills_page_and_readme_name_exactly_the_plugin_skills() -> None:
    skills = {path.parent.name for path in SKILLS.glob("*/SKILL.md")}
    page = SKILLS_PAGE.read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert set(re.findall(r"^## `/codetenet:([a-z-]+)`$", page, re.MULTILINE)) == skills
    for text in (page, readme):
        assert set(re.findall(r"/codetenet:([a-z][a-z-]*)", text)) == skills


def test_public_docs_name_only_the_plugin_skills() -> None:
    skills = {path.parent.name for path in SKILLS.glob("*/SKILL.md")}
    for path in PUBLIC_DOCS:
        text = path.read_text(encoding="utf-8")
        named = set(re.findall(r"/codetenet:([a-z][a-z-]*)", text))
        assert named <= skills, f"{path.name} names {sorted(named - skills)}"


def test_public_docs_name_no_internal_file_and_no_pre_release_label() -> None:
    for path in PUBLIC_DOCS:
        text = path.read_text(encoding="utf-8")
        for name in ("PLAN.md", "CLAUDE.md", "internal/"):
            assert name not in text, f"{path.name} names {name}"
        label = re.search(r"\b(alpha|beta|early version)\b", text, re.IGNORECASE)
        assert label is None, f"{path.name} says {label.group(0)}"
