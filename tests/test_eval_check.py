"""Smoke tests for scripts/eval_check.py, without Claude or Codex.

--prepare-only builds the demo the check runs would use, and runs nothing. The
Codex command, the git status check after a run and the reading of a run's
events and session files are tested as functions; no test runs codex.
"""

import importlib
import json
import shutil
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
SCRIPT = SCRIPTS / "eval_check.py"
RULES = ROOT / "demo" / "base" / ".codetenet" / "rules"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        (sys.executable, str(SCRIPT), *args),
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


@pytest.fixture
def scripts(monkeypatch):
    """The modules codex_runs and eval_check, imported from scripts/."""
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return importlib.import_module("codex_runs"), importlib.import_module("eval_check")


def git(repo: Path, *args: str) -> None:
    identity = ("-c", "user.name=Test", "-c", "user.email=test@example.invalid")
    subprocess.run(("git", *identity, *args), cwd=repo, check=True, capture_output=True)


def demo_like_repo(repo: Path) -> Path:
    """A repository like the demo: committed, changed and untracked files."""
    repo.mkdir(parents=True)
    git(repo, "init", "--quiet")
    for name in ("clean.txt", "edited.txt"):
        (repo / name).write_text("base\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "--quiet", "-m", "base")
    (repo / "edited.txt").write_text("edited\n", encoding="utf-8")
    (repo / "new.txt").write_text("new\n", encoding="utf-8")
    return repo


@needs_git
def test_rules_from_builds_the_demo_with_the_given_rules(tmp_path):
    rules_from = tmp_path / "rules"
    replaced = rules_from / "money" / "integer-cents.md"
    replaced.parent.mkdir(parents=True)
    original = (RULES / "money" / "integer-cents.md").read_text(encoding="utf-8")
    text = original.replace("integer number of cents", "whole number of cents")
    replaced.write_text(text, encoding="utf-8", newline="\n")
    out = tmp_path / "demo-repo"
    mode = ("--mode", "codetenet", "--prepare-only", "--repo", str(out))
    built = run(*mode, "--rules-from", str(rules_from))
    assert built.returncode == 0, built.stdout + built.stderr
    built_rule = out / ".codetenet" / "rules" / "money" / "integer-cents.md"
    assert built_rule.read_bytes() == replaced.read_bytes() != original.encode()
    other = out / ".codetenet" / "rules" / "python" / "no-print.md"
    assert other.read_bytes() == (RULES / "python" / "no-print.md").read_bytes()


def test_rules_from_needs_the_plain_check():
    for args in (("--mode", "baseline"), ("--mode", "codetenet", "--layered")):
        refused = run(*args, "--prepare-only", "--rules-from", "anywhere")
        assert refused.returncode == 2
        assert "--rules-from needs --mode codetenet, without --layered" in (
            refused.stderr
        )


def test_every_claude_command_runs_at_high_effort(scripts, monkeypatch):
    _, eval_check = scripts
    monkeypatch.setattr(eval_check, "claude_path", lambda: "claude")
    repo = ROOT / "build" / "demo-repo"
    for mode in ("baseline", "codetenet", "layered"):
        command = eval_check.claude_command("claude-sonnet-5-5", repo, None, mode)
        assert command[command.index("--effort") + 1] == "high"
        assert command.count("--effort") == 1


def test_the_codex_command_keeps_the_sandbox_and_its_own_home(scripts, monkeypatch):
    codex_runs, _ = scripts
    repo = ROOT / "build" / "demo-repo"
    command = codex_runs.exec_command("$codetenet:check", "gpt-6.2-sol", repo)
    assert command == [
        "codex",
        "exec",
        "$codetenet:check",
        "-m",
        "gpt-6.2-sol",
        "-c",
        'model_reasoning_effort="high"',
        "--sandbox",
        "workspace-write",
        "--json",
        "--disable",
        "apps",
        "-C",
        str(repo.resolve()),
    ]
    assert not [part for part in command if "danger-full-access" in part]
    assert not [part for part in command if part.startswith("--dangerously-")]
    # Every run sets the reasoning effort, and never to Codex's default low.
    efforts = [part for part in command if "reasoning_effort" in part]
    assert efforts == ['model_reasoning_effort="high"']
    assert not [part for part in command[:-1] if "low" in part]  # all but the path
    calls = []

    class Finished:
        returncode = 0

        def __init__(self, *args, **kwargs):
            calls.append((args, kwargs))

        def communicate(self, timeout=None):
            return "", ""

    monkeypatch.setattr(codex_runs.subprocess, "Popen", Finished)
    codex_runs.run(command, repo)
    (called,), options = calls[0]
    assert called == command
    assert options["env"] == {
        "HOME": str(Path.home()),
        "PATH": options["env"]["PATH"],
        "CODEX_HOME": str(ROOT / "build" / "codex-home"),
    }
    assert options["stdin"] == subprocess.DEVNULL


def test_a_codex_runs_timeout_counts_wall_clock_time(scripts, monkeypatch):
    # The monotonic clock stops while a Mac sleeps; the wall clock doesn't.
    codex_runs, _ = scripts
    now = [1000.0]
    killed = []

    class Stalled:
        returncode = None

        def __init__(self, *args, **kwargs):
            pass

        def communicate(self, timeout=None):
            if killed:
                return "", ""
            now[0] += 600  # ten minutes pass on the wall clock, asleep
            raise subprocess.TimeoutExpired("codex", timeout)

        def kill(self):
            killed.append(True)

    monkeypatch.setattr(codex_runs.subprocess, "Popen", Stalled)
    monkeypatch.setattr(codex_runs.time, "time", lambda: now[0])
    with pytest.raises(subprocess.TimeoutExpired):
        codex_runs.run(["codex", "exec", "p"], ROOT, timeout_s=20 * 60)
    assert killed
    assert now[0] - 1000.0 == 20 * 60


def test_a_resumed_codex_run_keeps_every_option_before_resume(scripts):
    codex_runs, _ = scripts
    repo = ROOT / "build" / "demo-repo"
    first = codex_runs.exec_command("$codetenet:rule-sets", "gpt-6.2-sol", repo)
    command = codex_runs.exec_command("Yes.", "gpt-6.2-sol", repo, resume="thread-1")
    assert command == ["codex", "exec", *first[3:], "resume", "thread-1", "Yes."]
    assert command.index("--sandbox") < command.index("resume")
    assert not [part for part in command if part.startswith("--dangerously-")]


def test_the_codex_command_takes_only_its_models_and_build(scripts, tmp_path):
    codex_runs, _ = scripts
    repo = ROOT / "build" / "demo-repo"
    for model in ("gpt-6.1-terra", "claude-sonnet-5-5"):
        with pytest.raises(ValueError, match="not a model for Codex runs"):
            codex_runs.exec_command("$codetenet:check", model, repo)
    assert codex_runs.exec_command("p", "gpt-6.3-astra", repo)[4] == "gpt-6.3-astra"
    for outside in (tmp_path, ROOT, ROOT / "build"):
        with pytest.raises(ValueError, match="Codex runs only there"):
            codex_runs.exec_command("$codetenet:check", "gpt-6.2-sol", outside)


def test_the_baseline_mode_and_other_models_are_refused_for_codex():
    for args, message in (
        (("--mode", "baseline"), "Codex runs have no baseline"),
        (("--baseline-dir", "build/eval"), "Codex runs have no baseline"),
        (("--model", "gpt-6.1-terra"), "--model gpt-6.2-sol or gpt-6.3-astra"),
        (("--repo", "demo-repo"), "runs only in a repository under"),
    ):
        refused = run("--tool", "codex", *args, "--prepare-only")
        assert refused.returncode == 2, refused.stdout
        assert message in refused.stderr


@needs_git
def test_a_changed_file_is_named_unless_allowed(scripts, tmp_path):
    codex_runs, _ = scripts
    repo = demo_like_repo(tmp_path / "repo")
    before = codex_runs.snapshot([repo])
    assert codex_runs.changes_outside(before) == []
    (repo / "clean.txt").write_text("changed\n", encoding="utf-8")
    (repo / "edited.txt").write_text("edited again\n", encoding="utf-8")
    (repo / "new.txt").unlink()
    (repo / "drafts").mkdir()
    (repo / "drafts" / "rule.md").write_text("draft\n", encoding="utf-8")
    names = ["clean.txt", "drafts/rule.md", "edited.txt", "new.txt"]
    expected = [(repo / name).as_posix() for name in names]
    assert codex_runs.changes_outside(before) == expected
    allowed = {repo: ["drafts/", "new.txt"]}
    assert codex_runs.changes_outside(before, allowed) == expected[::2]


@needs_git
def test_a_changed_file_fails_a_codex_run(scripts, tmp_path, monkeypatch, capsys):
    codex_runs, eval_check = scripts
    monkeypatch.setattr(codex_runs, "BUILD", tmp_path)
    repo = demo_like_repo(tmp_path / "demo-repo")

    def codex_that_edits(command, cwd, timeout_s=None):
        (repo / "clean.txt").write_text("edited by the run\n", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(codex_runs, "run", codex_that_edits)
    out = tmp_path / "out"
    out.mkdir()
    args = Namespace(
        repo=repo,
        layered=False,
        model="gpt-6.2-sol",
        codex="codex",
        out_dir=out,
        timeout_min=1,
    )
    assert eval_check.run_codex(1, args) is None
    printed = capsys.readouterr().out
    assert "run 1: failed: the check changes no file" in printed
    assert (repo / "clean.txt").as_posix() in printed
    assert not (out / "run-1.json").exists()


def test_a_runs_tokens_and_sub_agents_come_from_events_and_sessions(scripts, tmp_path):
    codex_runs, _ = scripts
    usage = {"input_tokens": 100, "cached_input_tokens": 80, "output_tokens": 7}
    spawn = {"type": "collab_tool_call", "tool": "spawn_agent", "status": "completed"}
    events = [
        {"type": "thread.started", "thread_id": "main"},
        {"type": "item.completed", "item": {**spawn, "receiver_thread_ids": ["a"]}},
        {"type": "item.completed", "item": {**spawn, "receiver_thread_ids": ["b"]}},
        {"type": "turn.completed", "usage": usage},
    ]
    day = tmp_path / "sessions" / "2026" / "12" / "18"
    day.mkdir(parents=True)

    def session(name, parent, minutes, tokens, effort="high"):
        start, end = (f"2026-12-18T10:{minute:02}:00Z" for minute in minutes)
        source = {"subagent": {"thread_spawn": {"parent_thread_id": parent}}}
        # A sub-agent's file starts with its parent's history, whose turn
        # ran at the parent's effort; its own turn comes after it.
        parent_turn = {"turn_id": f"{parent}-turn", "effort": "xhigh"}
        own_turn = {"turn_id": f"{name}-turn", "model": "gpt-6.2-sol"}
        usage_record = {"thread_id": name, "turn_id": f"{name}-turn"}
        records = [
            {"timestamp": start, "type": "session_meta", "payload": {"id": name}},
            {"timestamp": start, "type": "session_meta", "payload": {"id": parent}},
            {"timestamp": start, "type": "turn_context", "payload": parent_turn},
            {
                "timestamp": start,
                "type": "turn_context",
                "payload": {**own_turn, "effort": effort},
            },
            {"timestamp": end, "type": "token_usage_record", "payload": usage_record},
            {
                "timestamp": end,
                "type": "event_msg",
                "payload": {
                    "type": "token_count",
                    "info": {"total_token_usage": tokens},
                },
            },
        ]
        records[0]["payload"]["source"] = source if parent else "exec"
        lines = "\n".join(json.dumps(record) for record in records)
        (day / f"rollout-{name}.jsonl").write_text(lines + "\n", encoding="utf-8")

    session("main", None, (0, 5), usage)
    a_tokens = {"input_tokens": 10, "output_tokens": 1, "reasoning_output_tokens": 4}
    b_tokens = {"input_tokens": 10, "output_tokens": 1}
    session("a", "main", (1, 3), a_tokens)
    session("b", "main", (2, 4), b_tokens, "low")
    session("other", "elsewhere", (2, 4), {})
    run = codex_runs.summarize(events, 0, sessions_dir=tmp_path / "sessions")
    assert run["tokens"] == {
        "main": usage,
        "subagents": {
            "input_tokens": 20,
            "output_tokens": 2,
            "reasoning_output_tokens": 4,
        },
    }
    assert run["subagents_started"] == run["subagent_sessions"] == 2
    assert run["subagents_at_once"] == 2
    # Each thread's effort is that of its own turns, not its parent's history.
    assert run["requested_effort"] == "high"
    assert run["efforts"] == {"main": ["high"], "subagents": ["high", "low"]}
    assert run["reasoning_tokens"] == {"main": 0, "subagents": [4, 0]}
