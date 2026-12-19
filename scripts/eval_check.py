"""Run an evaluation headless in Claude Code or Codex and score it against the demo key.

Usage:
    uv run python scripts/eval_check.py --mode baseline --runs 3 [--model ID]
        [--out-dir DIR] [--timeout-min N] [--debug-logs]
    uv run python scripts/eval_check.py --mode codetenet --runs 3 [--model ID]
        [--out-dir DIR] [--baseline-dir DIR] [--timeout-min N] [--debug-logs]
    uv run python scripts/eval_check.py --mode codetenet --layered --extra-rules
        --runs 3 [--model ID] [--out-dir DIR] [--timeout-min N] [--debug-logs]
    uv run python scripts/eval_check.py --mode codetenet --rules-from DIR
        --runs 3 [--model ID] [--out-dir DIR] [--timeout-min N] [--debug-logs]
    uv run python scripts/eval_check.py --tool codex [--layered --extra-rules |
        --rules-from DIR] --runs 3 [--first-run N] [--model ID] [--out-dir DIR]
        [--timeout-min N]
    uv run python scripts/eval_check.py --mode baseline --prepare-only
    uv run python scripts/eval_check.py --mode MODE --score-only [--out-dir DIR]
        [--baseline-dir DIR]
    uv run python scripts/eval_check.py --tool codex --score-only [--layered
        --extra-rules | --rules-from DIR] [--out-dir DIR]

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

Codetenet mode measures the check skill. For each run it builds the demo
repository fresh, without a CLAUDE.md, and runs ``claude -p "/codetenet:check"``
in it with the plugin of this project (--plugin-dir plugin), the same settings
as the baseline and the tools of the evaluation flags. It then takes report.json
from the newest run folder under .codetenet/.runs/ and copies it, and the
findings files next to it, to --out-dir as run-N.report.json and
run-N.findings-NNN.json. run-N.json holds the run's model, date, duration,
cost, the report's summary (with the dropped findings) and its findings.

The check runs are scored with findings on allowed lines left out (the check
never reports them anyway), and the key's hard traps reported separately. With
--baseline-dir, the baseline reports saved there (made with the same model) are
scored the same way and compared with the check runs against the accuracy
targets: found, correct and agreement at least 95%, and the check at least as
good as the baseline on found and correct, and better on one.

With --layered (codetenet mode only), each run builds the layered demo
instead (make_demo_repo.py --layered, default build/demo-repo-layered/, its
rules repository next to it), and the allowed tools also include Agent, so the
check skill's sub-agents are allowed explicitly. With --extra-rules as well, the
layered demo has the scale test's extra rules (demo/extra-rules/) as a fourth
source, extra. The demo change follows those rules, so score.py counts every
finding on them as wrong and lists them; the runs are then measured against the
scale test's targets instead of a baseline: found, correct and agreement at
least 90%.

With --rules-from DIR (codetenet mode, plain demo only), each run builds the
demo with the rule files in DIR in place of the demo's rules that have the same
IDs (make_demo_repo.py --rules-from), for example rules written by a skill. The
files are read once, before the first build. The runs are scored against the
same answer key.

Each check run's run-N.json also records the tool, the Claude Code version, the
number of AI batches the engine wrote, and the --rules-from folder (null
without it).

With --tool codex (default claude), the check runs in Codex instead, with the
same demo builds, plain, layered or --rules-from, and the same scoring; the
mode is codetenet, and the baseline mode and --baseline-dir are usage errors,
because Codex runs have no baseline. The model is gpt-6.2-sol by default, and
gpt-6.3-astra is the only other one allowed. Before the first run the plugin
is installed fresh from the working tree into build/codex-home/, and each run
is ``codex exec '$codetenet:check'`` with the command of codex_runs.py, at
reasoning effort high, in a repository under build/. After each run, ``git
status --porcelain`` in the demo repository (and in the rules repository of
the layered demo) is compared with its state before the run: the check
changes no file, so any changed file fails the run and is named. A Codex run's
run-N.json also records the Codex version, the SHA-256 of the installed check
skill, the reasoning effort asked for and the one the main thread and each
sub-agent ran at, the tokens of the main thread (from the turn.completed
events) and of the sub-agents (from their session files), the reasoning tokens
of each, and the number of sub-agents started. The events, stderr, session
files and final message are saved next to it as run-N.events.jsonl,
run-N.stderr.txt, run-N.sessions/ and run-N.final.md. The scores are measured
against Codex's targets: found, correct and agreement at least 95% on the
plain demo, at least 90% with --layered --extra-rules, and found and correct
at least 90% with --rules-from.

--prepare-only builds the repository (with its CLAUDE.md in baseline mode) and
runs nothing. --score-only scores the run-N.json files already in --out-dir.
--first-run N numbers this invocation's runs from N (default 1), so a round
can go on in the same --out-dir, for example after a run that stopped; the
whole round is then scored with --score-only.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import codex_runs
import make_demo_repo
import score

from codetenet.model import Rule
from codetenet.rules.loader import load_rules

ROOT = Path(__file__).resolve().parent.parent
RULES_DIR = ROOT / "demo" / "base" / ".codetenet" / "rules"
PLUGIN_DIR = ROOT / "plugin"
DEFAULT_OUT_DIR = ROOT / "build" / "eval"
DEFAULT_MODEL = "claude-sonnet-5-5"
# Every headless Claude run reasons at high effort, never below.
CLAUDE_EFFORT = "high"
CODEX_CHECK_PROMPT = "$codetenet:check"
CODEX_SKILL = Path("codex-skills") / "check" / "SKILL.md"
MEMORY_FILES = ("CLAUDE.md", "CLAUDE.local.md", ".claude/CLAUDE.md")

BASELINE_PROMPT = (
    "Review the changes on this branch compared with main against the rules in "
    "CLAUDE.md. Report only violations on changed lines. "
    "Give each file's path relative to the repository root and the line number "
    "in the current version of the file."
)
ALLOWED_TOOLS = ("Bash(git *)", "Read", "Glob", "Grep")
CHECK_PROMPT = "/codetenet:check"
CHECK_TOOLS = ("Bash(codetenet *)", "Read", "Write", "Edit", "Glob", "Grep")
LAYERED_TOOLS = (*CHECK_TOOLS, "Agent")
TARGET_PCT = 95.0
SCALE_TARGET_PCT = 90.0
DESCRIBED_TARGET_PCT = 90.0
RUN_REPORT_RE = re.compile(r"run-(\d+)\.json")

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


def claude_path() -> str:
    """The path of the claude command."""
    claude = shutil.which("claude")
    if claude is None:
        raise SystemExit("The claude command is not on the PATH.")
    return claude


def claude_version() -> str:
    """The output of ``claude --version``, for the run reports."""
    result = subprocess.run(
        [claude_path(), "--version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
        check=False,
    )
    return result.stdout.strip() or f"unknown (exit {result.returncode})"


def claude_command(
    model: str, repo: Path, debug_log: Path | None, mode: str = "baseline"
) -> list[str]:
    """The headless ``claude -p`` command of one run of ``mode``.

    ``mode`` is ``baseline``, ``codetenet`` or ``layered`` (the check with Agent).
    """
    claude = claude_path()
    settings = {
        "claudeMdExcludes": parent_memory_files(repo),
        "autoMemoryEnabled": False,
    }
    if mode in ("codetenet", "layered"):
        command = [claude, "-p", CHECK_PROMPT, "--plugin-dir", str(PLUGIN_DIR)]
        tools = LAYERED_TOOLS if mode == "layered" else CHECK_TOOLS
    else:
        command = [claude, "-p", BASELINE_PROMPT]
        command += ["--json-schema", json.dumps(FINDING_SCHEMA)]
        tools = ALLOWED_TOOLS
    command += ["--model", model, "--effort", CLAUDE_EFFORT, "--output-format", "json"]
    command += ["--settings", json.dumps(settings)]
    command += ["--permission-mode", "acceptEdits", "--no-session-persistence"]
    if debug_log is not None:
        command += ["--debug-file", str(debug_log)]
    return [*command, "--allowedTools", *tools]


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


def collect_check_report(repo: Path, out_dir: Path, index: int) -> dict:
    """Copy the newest report.json of ``repo`` and its findings files to ``out_dir``.

    Returns the run folder's name, the report's summary and its findings.
    """
    runs_dir = repo / ".codetenet" / ".runs"
    folders = sorted(
        path for path in runs_dir.glob("*") if (path / "report.json").is_file()
    )
    if not folders:
        raise ValueError(f"no run folder under {runs_dir} has a report.json")
    newest = folders[-1]
    for path in sorted(newest.iterdir()):
        if path.name == "report.json" or path.name.startswith("findings-"):
            shutil.copyfile(path, out_dir / f"run-{index}.{path.name}")
    report = json.loads((newest / "report.json").read_text(encoding="utf-8"))
    request = json.loads((newest / "request.json").read_text(encoding="utf-8"))
    return {
        "run_folder": newest.name,
        "batches": len(request["batches"]),
        "summary": report["summary"],
        "findings": report["findings"],
    }


def run_body(args: argparse.Namespace, envelope: object, index: int) -> dict:
    """The mode's part of a run's report: its findings, and more for the check."""
    if args.mode == "codetenet":
        return collect_check_report(args.repo, args.out_dir, index)
    return {"findings": extract_findings(envelope)}


def build_repo(args: argparse.Namespace) -> None:
    """Build the repository of one run fresh, as the mode and options say."""
    if args.mode == "baseline":
        prepare_repo(args.repo)
    elif args.layered:
        make_demo_repo.build_layered(args.repo, args.extra_rules)
    else:
        make_demo_repo.build(args.repo, args.rules)


def run_once(index: int, args: argparse.Namespace) -> Path | None:
    """Run one evaluation; return its report's path, or None when it failed."""
    build_repo(args)
    runner = run_codex if args.tool == "codex" else run_claude
    report = runner(index, args)
    if report is None:
        return None
    report_path = args.out_dir / f"run-{index}.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report_path


def report_head(args: argparse.Namespace, date: str, duration: float) -> dict:
    """The fields that begin every run's report."""
    return {
        "mode": args.mode,
        "tool": args.tool,
        "model": args.model,
        "layered": args.layered,
        "extra_rules": args.extra_rules,
        "rules_from": None if args.rules_from is None else args.rules_from.as_posix(),
        "date": date,
        "duration_s": duration,
    }


def run_claude(index: int, args: argparse.Namespace) -> dict | None:
    """Run ``claude -p`` once; return the run's report, or None when it failed."""
    repo = args.repo
    debug_log = None
    if args.debug_logs:
        debug_log = (args.out_dir / f"run-{index}.debug.log").resolve()
    mode = "layered" if args.layered else args.mode
    command = claude_command(args.model, repo, debug_log, mode)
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
        body = run_body(args, envelope, index)
        message = _result_message(envelope)
    except (json.JSONDecodeError, ValueError, KeyError, OSError) as error:
        print(f"run {index}: can't read the findings ({error}); see {raw_path}")
        return None
    report = {
        **report_head(args, date, duration),
        "claude_version": args.claude_version,
        "cost_usd": message.get("total_cost_usd"),
        "num_turns": message.get("num_turns"),
        **body,
    }
    cost, found = report["cost_usd"], len(report["findings"])
    print(f"run {index}: {found} findings, {duration} s, cost {cost} USD")
    return report


def watched_repos(args: argparse.Namespace) -> list[Path]:
    """The repositories a Codex run of the check could reach.

    The demo repository, and the rules repository next to the layered demo.
    """
    repos = [args.repo]
    if args.layered:
        repos.append(args.repo.parent / make_demo_repo.RULES_REPO)
    return repos


def run_codex(index: int, args: argparse.Namespace) -> dict | None:
    """Run ``codex exec`` once; return the run's report, or None when it failed.

    A run fails when Codex fails, when it changed a file in a repository it
    could reach (the check changes none), or when its report can't be read.
    """
    repo = args.repo
    before = codex_runs.snapshot(watched_repos(args))
    command = codex_runs.exec_command(CODEX_CHECK_PROMPT, args.model, repo, args.codex)
    # Wall-clock time, sleep included, as the timeout counts it.
    since = time.time()
    date = datetime.now(UTC).isoformat(timespec="seconds")
    print(f"run {index}: codex exec in {repo} with {args.model} ...", flush=True)
    try:
        result = codex_runs.run(command, repo, args.timeout_min * 60)
    except subprocess.TimeoutExpired:
        print(f"run {index}: timed out after {args.timeout_min} minutes")
        return None
    duration = round(time.time() - since, 1)
    events_path = args.out_dir / f"run-{index}.events.jsonl"
    events_path.write_text(result.stdout, encoding="utf-8")
    stderr_path = args.out_dir / f"run-{index}.stderr.txt"
    stderr_path.write_text(result.stderr, encoding="utf-8")
    if result.returncode != 0:
        print(f"run {index}: codex exited {result.returncode}\n{result.stderr}")
        return None
    changed = codex_runs.changes_outside(before)
    if changed:
        print(f"run {index}: failed: the check changes no file, and the run changed:")
        print("\n".join(f"  {path}" for path in changed))
        return None
    try:
        events = codex_runs.read_events(result.stdout)
        sessions = args.out_dir / f"run-{index}.sessions"
        run = codex_runs.summarize(events, since, sessions)
        body = collect_check_report(repo, args.out_dir, index)
    except (ValueError, KeyError, OSError) as error:
        print(f"run {index}: can't read the run ({error}); see {events_path}")
        return None
    final = args.out_dir / f"run-{index}.final.md"
    final.write_text(codex_runs.final_message(events), encoding="utf-8")
    report = {
        **report_head(args, date, duration),
        "codex_version": args.codex_version,
        "skill_sha256": args.skill_sha256,
        **run,
        **body,
    }
    print(f"run {index}: {codex_summary(report)}")
    return report


def codex_summary(report: dict) -> str:
    """One line on a Codex run: findings, time, sub-agents and tokens."""
    main, subs = report["tokens"]["main"], report["tokens"]["subagents"]

    def tokens(usage: dict) -> str:
        sent, received = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
        return f"{sent:,} in / {received:,} out"

    efforts, reasoning = report["efforts"], report["reasoning_tokens"]
    return (
        f"{len(report['findings'])} findings, {report['duration_s']} s, "
        f"{report['batches']} batches, {report['subagents_started']} sub-agents "
        f"({report['subagents_at_once']} at once); tokens: main {tokens(main)}, "
        f"sub-agents {tokens(subs)}; effort: main {', '.join(efforts['main'])}, "
        f"sub-agents {'; '.join(efforts['subagents']) or 'none'}; reasoning "
        f"tokens: main {reasoning['main']:,}, sub-agents {reasoning['subagents']}"
    )


def saved_reports(out_dir: Path) -> list[Path]:
    """The run-N.json reports in ``out_dir``, in run order."""
    numbered = [
        (int(match.group(1)), path)
        for path in out_dir.glob("run-*.json")
        if (match := RUN_REPORT_RE.fullmatch(path.name))
    ]
    return [path for _, path in sorted(numbered)]


def check_one_model(reports: list[Path]) -> str:
    """The model of the reports; raise ValueError when they record different ones."""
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
    return next(iter(models), "None")


def target_results(check: dict, baseline: dict) -> list[tuple[str, bool]]:
    """Each accuracy target with whether the check's summary meets it."""
    found, correct = check["average"]["found_pct"], check["average"]["correct_pct"]
    base_found = baseline["average"]["found_pct"]
    base_correct = baseline["average"]["correct_pct"]
    agreement = check["agreement_pct"]
    as_good = (
        found is not None
        and correct is not None
        and found >= base_found
        and correct >= base_correct
        and (found > base_found or correct > base_correct)
    )
    return [
        (f"found >= {TARGET_PCT:g}%", found >= TARGET_PCT),
        (f"correct >= {TARGET_PCT:g}%", correct is not None and correct >= TARGET_PCT),
        (
            f"agreement >= {TARGET_PCT:g}%",
            agreement is not None and agreement >= TARGET_PCT,
        ),
        (
            "at least as good as the baseline on found and correct, better on one",
            as_good,
        ),
    ]


def _row(name: str, summary: dict) -> str:
    average = summary["average"]
    cells = (average["found_pct"], average["correct_pct"], summary["agreement_pct"])
    return name.ljust(10) + "".join(f"  {_cell(cell):>11}" for cell in cells)


def _cell(value: float | None) -> str:
    return "n/a" if value is None else str(value)


def comparison(check: dict, baseline_dir: Path, model: str) -> str:
    """The baseline's scores, the check's next to them and the targets, as text."""
    reports = saved_reports(baseline_dir)
    if not reports:
        raise ValueError(f"no run-N.json baseline reports in {baseline_dir}")
    baseline_model = check_one_model(reports)
    if baseline_model != model:
        raise ValueError(
            f"the baseline in {baseline_dir} was made with {baseline_model}, "
            f"the check runs with {model}; compare like with like"
        )
    baseline = score.score_files(reports, leave_out_allowed=True)
    baseline["hard_traps"] = []  # not part of the comparison
    header = "".ljust(10) + "".join(
        f"  {title:>11}" for title in ("found %", "correct %", "agreement %")
    )
    lines = [
        f"Baseline ({model}, {baseline_dir}), allowed lines left out:",
        score.format_table(baseline),
        "",
        "Comparison (averages over the runs; hard traps are not part of it):",
        header,
        _row("baseline", baseline),
        _row("codetenet", check),
        "",
        "Targets:",
    ]
    for name, met in target_results(check, baseline):
        lines.append(f"  {'met   ' if met else 'MISSED'}  {name}")
    return "\n".join(lines)


def target_lines(results: list[tuple[str, float | None]], target_pct: float) -> str:
    """Targets of ``target_pct`` and whether each value meets its own, as text."""
    lines = ["Targets (averages over the runs; hard traps are not part of them):"]
    for name, value in results:
        met = value is not None and value >= target_pct
        target = f"{name} >= {target_pct:g}%: {_cell(value)}"
        lines.append(f"  {'met   ' if met else 'MISSED'}  {target}")
    return "\n".join(lines)


def scale_targets(check: dict) -> str:
    """The scale test's targets and whether the check's summary meets each one."""
    found, correct = check["average"]["found_pct"], check["average"]["correct_pct"]
    results = [
        ("found", found),
        ("correct (findings on extra rules are wrong)", correct),
        ("agreement", check["agreement_pct"]),
    ]
    return target_lines(results, SCALE_TARGET_PCT)


def codex_targets(check: dict, args: argparse.Namespace) -> str | None:
    """Codex's targets for the demo of ``args``; None for the layered demo alone.

    The plain demo: found, correct and agreement at least 95%. With
    --rules-from: found and correct at least 90%. With --layered --extra-rules
    the scale test's targets apply, as for Claude.
    """
    if args.extra_rules:
        return scale_targets(check)
    if args.layered:
        return None
    found, correct = check["average"]["found_pct"], check["average"]["correct_pct"]
    if args.rules_from is not None:
        return target_lines(
            [("found", found), ("correct", correct)], DESCRIBED_TARGET_PCT
        )
    results = [
        ("found", found),
        ("correct", correct),
        ("agreement", check["agreement_pct"]),
    ]
    return target_lines(results, TARGET_PCT)


def print_scores(args: argparse.Namespace, reports: list[Path]) -> None:
    """Print the scores of ``reports`` and, for the check, the comparison."""
    model = check_one_model(reports)
    if args.mode == "baseline":
        print(score.format_table(score.score_files(reports)))
        print("\nWith findings on allowed lines left out:")
    extra = score.DEFAULT_EXTRA_RULES if args.extra_rules else None
    check = score.score_files(reports, leave_out_allowed=True, extra_rules=extra)
    print(score.format_table(check))
    if args.mode == "codetenet":
        dropped = [_dropped(path) for path in reports]
        print("dropped findings per run: " + "; ".join(dropped))
        if args.tool == "codex":
            targets = codex_targets(check, args)
            if targets is not None:
                print("\n" + targets)
        elif args.extra_rules:
            print("\n" + scale_targets(check))
        elif args.baseline_dir is not None:
            print("\n" + comparison(check, args.baseline_dir, model))


def _dropped(path: Path) -> str:
    data = json.loads(path.read_text(encoding="utf-8"))
    dropped = (
        data.get("summary", {}).get("dropped", {}) if isinstance(data, dict) else {}
    )
    detail = ", ".join(f"{reason}: {count}" for reason, count in dropped.items())
    return f"{path.stem} {detail or 'none'}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--tool",
        choices=["claude", "codex"],
        default="claude",
        help="run the evaluation in Claude Code (default) or in Codex",
    )
    parser.add_argument(
        "--mode",
        choices=["baseline", "codetenet"],
        help="default: baseline with claude, codetenet with codex",
    )
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument(
        "--first-run", type=int, default=1, help="the number of the first run"
    )
    parser.add_argument(
        "--model",
        help=f"default: {DEFAULT_MODEL} with claude, {codex_runs.DEFAULT_MODEL} "
        f"with codex, which takes only {' or '.join(codex_runs.MODELS)}",
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--timeout-min", type=float, default=20.0)
    parser.add_argument("--baseline-dir", type=Path)
    parser.add_argument("--debug-logs", action="store_true")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--score-only", action="store_true")
    parser.add_argument(
        "--layered", action="store_true", help="check the layered demo (codetenet)"
    )
    parser.add_argument(
        "--extra-rules",
        action="store_true",
        help="with --layered: add the extra rules as the source extra and score them",
    )
    parser.add_argument(
        "--rules-from",
        type=Path,
        metavar="DIR",
        help="(codetenet, plain demo) build the demo with the rule files in DIR in "
        "place of the demo's rules that have the same IDs",
    )
    args = parser.parse_args()
    if args.first_run < 1:
        parser.error("--first-run takes a number from 1")
    if args.tool == "codex":
        check_codex_args(parser, args)
    args.mode = args.mode or "baseline"
    args.model = args.model or DEFAULT_MODEL
    if args.layered and args.mode != "codetenet":
        parser.error("--layered needs --mode codetenet")
    if args.extra_rules and not args.layered:
        parser.error("--extra-rules needs --layered")
    if args.rules_from is not None and (args.mode != "codetenet" or args.layered):
        parser.error("--rules-from needs --mode codetenet, without --layered")
    args.rules = None
    if args.rules_from is not None:
        args.rules = make_demo_repo.replacement_rules(args.rules_from)
    if args.repo is None:
        layered = make_demo_repo.LAYERED_OUT
        args.repo = layered if args.layered else make_demo_repo.DEFAULT_OUT
    if args.tool == "codex" and not codex_runs.inside_build(args.repo):
        parser.error(f"--tool codex runs only in a repository under {codex_runs.BUILD}")
    return args


def check_codex_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Refuse what Codex runs don't have; set the mode and the model's default."""
    if args.mode == "baseline" or args.baseline_dir is not None:
        parser.error(
            "--tool codex measures the check only (--mode codetenet): Codex runs "
            "have no baseline, so --mode baseline and --baseline-dir are for Claude"
        )
    if args.debug_logs:
        parser.error("--debug-logs is for Claude runs")
    args.mode = "codetenet"
    args.model = args.model or codex_runs.DEFAULT_MODEL
    if args.model not in codex_runs.MODELS:
        parser.error(f"--tool codex takes --model {' or '.join(codex_runs.MODELS)}")


def start_tool(args: argparse.Namespace) -> None:
    """Record the tool's version; for Codex, install the plugin fresh first."""
    if args.tool == "claude":
        args.claude_version = claude_version()
        return
    args.codex = codex_runs.codex_path()
    args.codex_version = codex_runs.version(args.codex)
    installed = codex_runs.install_plugin(args.codex)
    args.skill_sha256 = codex_runs.sha256(installed / CODEX_SKILL)
    print(f"Installed {codex_runs.PLUGIN} from the working tree in {installed}")
    print(f"{args.codex_version}; {CODEX_SKILL.as_posix()} {args.skill_sha256}")


def main() -> int:
    args = parse_args()
    if args.prepare_only:
        build_repo(args)
        rules = " with the rules in CLAUDE.md" if args.mode == "baseline" else ""
        print(f"Built {args.repo}{rules}.")
        return 0
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.score_only:
        reports = saved_reports(args.out_dir)
    else:
        start_tool(args)
        reports = []
        for index in range(args.first_run, args.first_run + args.runs):
            report = run_once(index, args)
            if report is None:
                return 1
            reports.append(report)
    if not reports:
        print(f"No run-N.json reports in {args.out_dir}.")
        return 1
    try:
        print_scores(args, reports)
    except (OSError, ValueError, KeyError) as error:
        print(f"eval_check.py: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
