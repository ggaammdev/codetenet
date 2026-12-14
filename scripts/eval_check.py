"""Run an evaluation headless with Claude Code and score it against the demo key.

Usage:
    uv run python scripts/eval_check.py --mode baseline --runs 3 [--model ID]
        [--out-dir DIR] [--timeout-min N] [--debug-logs]
    uv run python scripts/eval_check.py --mode baseline --prepare-only
    uv run python scripts/eval_check.py --score-only [--out-dir DIR]

Baseline mode measures plain Claude Code without CodeTenet. For each run it
builds the demo repository fresh with make_demo_repo.py, writes all the demo
rules in full (statement, Why, Don't, Do) into a CLAUDE.md at the repository
root, and keeps that file out of the change through .git/info/exclude. It then
runs ``claude -p`` inside the repository without any plugin, with the review
prompt below, structured output (--json-schema) and read-only tools.

The demo repository is built inside this project, so Claude Code would also
read this project's own CLAUDE.md files from the parent folders. The run
excludes them with the ``claudeMdExcludes`` setting and turns auto memory off,
so the rules the model sees are only the demo's.

Each run writes to --out-dir (default build/eval/): run-N.raw.json, the
envelope printed by ``claude --output-format json``, and run-N.json, a report
with the run's model, date, duration, cost and ``findings``. The runs of this
invocation, and only those, are then scored together with score.py. A run that
fails stops the evaluation. Reports made with different models are never
scored together.

--prepare-only builds the repository with its CLAUDE.md and runs nothing.
--score-only scores the run-N.json files already in --out-dir.
"""

import argparse
import json
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import make_demo_repo
import score

from codetenet.model import Rule
from codetenet.rules.loader import load_rules

ROOT = Path(__file__).resolve().parent.parent
RULES_DIR = ROOT / "demo" / "base" / ".codetenet" / "rules"
DEFAULT_OUT_DIR = ROOT / "build" / "eval"
DEFAULT_MODEL = "claude-sonnet-5-5"
MEMORY_FILES = ("CLAUDE.md", "CLAUDE.local.md", ".claude/CLAUDE.md")

BASELINE_PROMPT = (
    "Review the changes on this branch compared with main against the rules in "
    "CLAUDE.md. Report only violations on changed lines. "
    "Give each file's path relative to the repository root and the line number "
    "in the current version of the file."
)
ALLOWED_TOOLS = ("Bash(git *)", "Read", "Glob", "Grep")

FINDING_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "rule_id": {"type": "string"},
                    "file": {"type": "string"},
                    "line": {"type": "integer"},
                    "quote": {"type": "string"},
                    "explanation": {"type": "string"},
                },
                "required": ["rule_id", "file", "line", "quote", "explanation"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["findings"],
    "additionalProperties": False,
}


def rule_markdown(rule: Rule) -> str:
    """One rule in full as a CLAUDE.md section."""
    scope = [f"Severity: {rule.severity}."]
    if rule.languages:
        scope.append(f"Languages: {', '.join(rule.languages)}.")
    if rule.paths:
        scope.append(f"Only in: {', '.join(rule.paths)}.")
    if rule.exclude:
        scope.append(f"Not in: {', '.join(rule.exclude)}.")
    parts = [f"## {rule.id}: {rule.title}", " ".join(scope), rule.statement]
    parts += ["### Why", rule.why, "### Don't"]
    parts += [f"```\n{example.code}\n```" for example in rule.dont_examples]
    parts.append("### Do")
    parts += [f"```\n{example.code}\n```" for example in rule.do_examples]
    return "\n\n".join(parts)


def rules_claude_md() -> str:
    """The CLAUDE.md text with every demo rule."""
    rules = load_rules(RULES_DIR)
    intro = (
        "# Coding rules\n\n"
        "Every change in this repository must follow these rules. "
        "Each rule has an ID, a reason, and examples of code that breaks it "
        "(Don't) and code that follows it (Do)."
    )
    return "\n\n".join([intro, *(rule_markdown(rule) for rule in rules)]) + "\n"


def prepare_repo(repo: Path) -> None:
    """Build the demo repository fresh and add the rules as CLAUDE.md."""
    make_demo_repo.build(repo)
    (repo / "CLAUDE.md").write_text(rules_claude_md(), encoding="utf-8")
    exclude = repo / ".git" / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    with exclude.open("a", encoding="utf-8") as file:
        file.write("/CLAUDE.md\n")


def parent_memory_files(repo: Path) -> list[str]:
    """CLAUDE.md files in the folders above ``repo`` that Claude Code would read."""
    found = []
    for folder in repo.resolve().parents:
        for name in MEMORY_FILES:
            if (folder / name).is_file():
                found.append((folder / name).as_posix())
    return found


def claude_command(model: str, repo: Path, debug_log: Path | None) -> list[str]:
    """The headless ``claude -p`` command of one baseline run."""
    claude = shutil.which("claude")
    if claude is None:
        raise SystemExit("The claude command is not on the PATH.")
    settings = {
        "claudeMdExcludes": parent_memory_files(repo),
        "autoMemoryEnabled": False,
    }
    command = [claude, "-p", BASELINE_PROMPT, "--model", model]
    command += ["--output-format", "json"]
    command += ["--json-schema", json.dumps(FINDING_SCHEMA)]
    command += ["--settings", json.dumps(settings)]
    command += ["--permission-mode", "acceptEdits", "--no-session-persistence"]
    if debug_log is not None:
        command += ["--debug-file", str(debug_log)]
    return [*command, "--allowedTools", *ALLOWED_TOOLS]


def _result_message(envelope: object) -> dict:
    if isinstance(envelope, list):
        results = [
            m for m in envelope if isinstance(m, dict) and m.get("type") == "result"
        ]
        envelope = results[-1] if results else {}
    if not isinstance(envelope, dict):
        raise ValueError("the output is not a JSON object")
    return envelope


def _parse_json_text(text: str) -> object:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end < start:
            raise
        return json.loads(text[start : end + 1])


def extract_findings(envelope: object) -> list[dict]:
    """The findings of a ``claude --output-format json`` envelope."""
    result = _result_message(envelope)
    structured = result.get("structured_output")
    if structured is None:
        structured = result.get("result")
    if isinstance(structured, str):
        structured = _parse_json_text(structured)
    if isinstance(structured, dict):
        structured = structured.get("findings")
    if not isinstance(structured, list):
        raise ValueError("no findings list in the output")
    return structured


def run_once(index: int, args: argparse.Namespace) -> Path | None:
    """Run one evaluation; return its report's path, or None when it failed."""
    repo = args.repo
    prepare_repo(repo)
    debug_log = None
    if args.debug_logs:
        debug_log = (args.out_dir / f"run-{index}.debug.log").resolve()
    command = claude_command(args.model, repo, debug_log)
    started, date = time.monotonic(), datetime.now(UTC).isoformat(timespec="seconds")
    print(f"run {index}: claude -p in {repo} with {args.model} ...", flush=True)
    try:
        result = subprocess.run(
            command,
            cwd=repo,
            capture_output=True,
            text=True,
            encoding="utf-8",
            stdin=subprocess.DEVNULL,
            timeout=args.timeout_min * 60,
            check=False,
        )
    except subprocess.TimeoutExpired:
        print(f"run {index}: timed out after {args.timeout_min} minutes")
        return None
    duration = round(time.monotonic() - started, 1)
    raw_path = args.out_dir / f"run-{index}.raw.json"
    raw_path.write_text(result.stdout, encoding="utf-8")
    if result.returncode != 0:
        print(f"run {index}: claude exited {result.returncode}\n{result.stderr}")
        return None
    try:
        envelope = json.loads(result.stdout)
        findings = extract_findings(envelope)
    except (json.JSONDecodeError, ValueError) as error:
        print(f"run {index}: can't read the findings ({error}); see {raw_path}")
        return None
    message = _result_message(envelope)
    report = {
        "mode": args.mode,
        "model": args.model,
        "date": date,
        "duration_s": duration,
        "cost_usd": message.get("total_cost_usd"),
        "num_turns": message.get("num_turns"),
        "findings": findings,
    }
    report_path = args.out_dir / f"run-{index}.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    cost = report["cost_usd"]
    print(f"run {index}: {len(findings)} findings, {duration} s, cost {cost} USD")
    return report_path


def saved_reports(out_dir: Path) -> list[Path]:
    """The run-N.json reports in ``out_dir``, in run order."""
    paths = [p for p in out_dir.glob("run-*.json") if not p.name.endswith(".raw.json")]
    return sorted(paths, key=lambda p: int(p.stem.split("-")[1]))


def check_one_model(reports: list[Path]) -> None:
    """Raise ValueError when the reports record different models."""
    models: dict[str, list[str]] = {}
    for path in reports:
        data = json.loads(path.read_text(encoding="utf-8"))
        model = data.get("model") if isinstance(data, dict) else None
        models.setdefault(str(model), []).append(path.name)
    if len(models) > 1:
        detail = "; ".join(f"{m}: {', '.join(names)}" for m, names in models.items())
        raise ValueError(
            f"the reports were made with different models ({detail}). "
            "Score each model's reports separately."
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=["baseline"], default="baseline")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--repo", type=Path, default=make_demo_repo.DEFAULT_OUT)
    parser.add_argument("--timeout-min", type=float, default=20.0)
    parser.add_argument("--debug-logs", action="store_true")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--score-only", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.prepare_only:
        prepare_repo(args.repo)
        print(f"Built {args.repo} with the rules in CLAUDE.md.")
        return 0
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.score_only:
        reports = saved_reports(args.out_dir)
    else:
        reports = []
        for index in range(1, args.runs + 1):
            report = run_once(index, args)
            if report is None:
                return 1
            reports.append(report)
    if not reports:
        print(f"No run-N.json reports in {args.out_dir}.")
        return 1
    try:
        check_one_model(reports)
    except (OSError, ValueError) as error:
        print(f"eval_check.py: {error}", file=sys.stderr)
        return 2
    print(score.format_table(score.score_files(reports)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
