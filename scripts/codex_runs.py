"""Headless Codex runs for the evaluations, and what a run did.

eval_check.py --tool codex runs the check with these helpers. Other evaluation
scripts can import them too (``import codex_runs``, with scripts/ on the path).

The command is ``codex exec '<prompt>' -m MODEL -c
model_reasoning_effort="high" --sandbox workspace-write --json --disable apps
-C REPO``, run with stdin closed in an environment that holds only HOME, PATH
and CODEX_HOME. A developer's next message in the same session is ``codex exec
<the same options> resume THREAD_ID '<prompt>'``: the options come before
``resume``, which doesn't take ``--sandbox`` or ``-C`` itself. Every run sets
the reasoning effort to REASONING_EFFORT, ``high``, never Codex's default
``low``; codex exec has no flag of its own for it, and its sub-agents inherit
the main thread's effort. CODEX_HOME is
build/codex-home/, the project's own Codex home with the sign-in for these
runs, so a developer's own Codex setup is neither measured nor changed.
``--disable apps`` keeps the account's app tools out of the run. Only the
models in MODELS can be run, and only in a repository under build/. Nothing
here switches the sandbox, the approvals or the network off, and nothing reads
the home's auth.json.

install_plugin installs the plugin fresh from the working tree before a round
of runs (the marketplace ``codetenet`` is this project's root), and checks that
the installed copy is plugin/ byte for byte, so the texts measured are the
working tree's.

snapshot and changes_outside compare ``git status --porcelain`` in each
repository a run could reach, before and after it, with each listed file's
content hash: a file whose status or content changed outside the paths the
caller allows fails the run.

summarize reads what a run did from its events (``--json``) and its session
files under build/codex-home/sessions/: the main thread's tokens are in the
turn.completed events, each sub-agent's in its own session file (the last
token_count), and a started sub-agent is a completed ``collab_tool_call`` item
of the tool ``spawn_agent``. The effort each thread actually ran at is read from
the turn_context records of its own turns (a sub-agent's file starts with a copy
of its parent's history, whose turns are not its own), and its reasoning tokens
from its tokens. The runs therefore keep their session files (no
``--ephemeral``).
"""

import hashlib
import json
import os
import shutil
import subprocess
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
CODEX_HOME = BUILD / "codex-home"
SESSIONS = CODEX_HOME / "sessions"
PLUGIN_DIR = ROOT / "plugin"
PLUGIN = "codetenet@codetenet"
MODELS = ("gpt-6.2-sol", "gpt-6.3-astra")
DEFAULT_MODEL = MODELS[0]
REASONING_EFFORT = "high"
INSTALLED_ROOT = "Installed plugin root:"
ACCOUNT_PLUGINS = "openai-curated"
SKIPPED_NAMES = {".DS_Store"}
WAIT_STEP_S = 15.0


def environment() -> dict[str, str]:
    """The environment of every codex command: HOME, PATH and CODEX_HOME only."""
    return {
        "HOME": str(Path.home()),
        "PATH": os.environ.get("PATH", ""),
        "CODEX_HOME": str(CODEX_HOME),
    }


def codex_path() -> str:
    """The path of the codex command on the runs' PATH."""
    codex = shutil.which("codex", path=environment()["PATH"])
    if codex is None:
        raise SystemExit("The codex command is not on the PATH.")
    return codex


def inside_build(path: Path) -> bool:
    """Whether ``path`` is a folder strictly inside build/."""
    resolved, build = path.resolve(), BUILD.resolve()
    return resolved != build and resolved.is_relative_to(build)


def exec_command(
    prompt: str,
    model: str,
    repo: Path,
    codex: str = "codex",
    resume: str | None = None,
) -> list[str]:
    """The headless ``codex exec`` command of one run of ``prompt`` in ``repo``.

    With ``resume``, a thread ID, the command sends ``prompt`` as the next
    message of that session, with the same options.

    Raise ValueError for a model that is not in MODELS, or a repository that is
    not inside build/.
    """
    if model not in MODELS:
        raise ValueError(
            f"{model} is not a model for Codex runs; use {' or '.join(MODELS)}"
        )
    if not inside_build(repo):
        raise ValueError(f"{repo} is not inside {BUILD}; Codex runs only there")
    options = [
        "-m",
        model,
        "-c",
        f'model_reasoning_effort="{REASONING_EFFORT}"',
        "--sandbox",
        "workspace-write",
        "--json",
        "--disable",
        "apps",
        "-C",
        str(repo.resolve()),
    ]
    if resume is None:
        return [codex, "exec", prompt, *options]
    return [codex, "exec", *options, "resume", resume, prompt]


def run(
    command: Sequence[str], cwd: Path, timeout_s: float | None = None
) -> subprocess.CompletedProcess[str]:
    """Run a codex command in the runs' environment, with stdin closed.

    ``timeout_s`` counts wall-clock time, sleep included: the monotonic clock
    that ``subprocess.run`` times with stops while a Mac sleeps, so a run that
    stalled in sleep would never time out. Past it, the command is killed and
    subprocess.TimeoutExpired is raised.
    """
    process = subprocess.Popen(
        list(command),
        cwd=cwd,
        env=environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
    )
    deadline = None if timeout_s is None else time.time() + timeout_s
    while True:
        try:
            stdout, stderr = process.communicate(timeout=WAIT_STEP_S)
            break
        except subprocess.TimeoutExpired:
            if deadline is not None and time.time() >= deadline:
                process.kill()
                process.communicate()
                raise subprocess.TimeoutExpired(list(command), timeout_s) from None
    return subprocess.CompletedProcess(
        list(command), process.returncode, stdout, stderr
    )


def version(codex: str) -> str:
    """The output of ``codex --version``, for the run reports."""
    result = run([codex, "--version"], ROOT)
    return result.stdout.strip() or f"unknown (exit {result.returncode})"


def install_plugin(codex: str) -> Path:
    """Install the plugin fresh from the working tree; return the installed folder.

    Stop when a step fails or when the installed copy differs from plugin/.
    """
    steps = (
        ("plugin", "marketplace", "add", str(ROOT)),
        ("plugin", "remove", PLUGIN),
        ("plugin", "add", PLUGIN),
    )
    output = ""
    for step in steps:
        result = run([codex, *step], ROOT)
        output = result.stdout + result.stderr
        if result.returncode != 0:
            raise SystemExit(
                f"codex {' '.join(step)} failed (exit {result.returncode}):\n{output}"
            )
    installed = installed_root(output)
    differ = differing_files(PLUGIN_DIR, installed)
    if differ:
        raise SystemExit(
            f"The installed plugin in {installed} differs from {PLUGIN_DIR} in: "
            f"{', '.join(differ)}"
        )
    return installed


def installed_root(output: str) -> Path:
    """The installed folder that ``codex plugin add`` names in its output."""
    for line in output.splitlines():
        if line.startswith(INSTALLED_ROOT):
            return Path(line.removeprefix(INSTALLED_ROOT).strip())
    raise SystemExit(f"codex plugin add named no installed folder:\n{output}")


def _files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and path.name not in SKIPPED_NAMES
    }


def differing_files(source: Path, copy: Path) -> list[str]:
    """The files that are missing, extra or different in ``copy``."""
    expected, found = _files(source), _files(copy)
    names = expected.keys() | found.keys()
    return sorted(name for name in names if expected.get(name) != found.get(name))


def sha256(path: Path) -> str:
    """The SHA-256 of a file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_state(repo: Path) -> dict[str, str]:
    """Each file ``git status --porcelain`` lists in ``repo``: its status and hash.

    A listed file that doesn't exist (deleted) has the hash ``-``.
    """
    result = subprocess.run(
        ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
        cwd=repo,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        error = result.stderr.decode("utf-8", errors="replace")
        raise SystemExit(f"git status failed in {repo}:\n{error}")
    entries = iter(result.stdout.decode("utf-8").split("\0"))
    state = {}
    for entry in entries:
        if not entry:
            continue
        code, path = entry[:2], entry[3:]
        if "R" in code or "C" in code:
            next(entries, None)  # the path the file was renamed or copied from
        file = repo / path
        state[path] = f"{code} {sha256(file) if file.is_file() else '-'}"
    return state


def snapshot(repos: Sequence[Path]) -> dict[Path, dict[str, str]]:
    """The git state of each repository, before a run."""
    return {repo: tree_state(repo) for repo in repos}


def changed_files(before: Mapping[str, str], after: Mapping[str, str]) -> list[str]:
    """The files whose status or content differ between two states."""
    paths = before.keys() | after.keys()
    return sorted(path for path in paths if before.get(path) != after.get(path))


def outside(paths: Sequence[str], allowed: Sequence[str]) -> list[str]:
    """The paths no allowed entry covers; an entry that ends in / covers a folder."""

    def covered(path: str) -> bool:
        return any(
            path == entry or (entry.endswith("/") and path.startswith(entry))
            for entry in allowed
        )

    return [path for path in paths if not covered(path)]


def changes_outside(
    before: Mapping[Path, Mapping[str, str]],
    allowed: Mapping[Path, Sequence[str]] | None = None,
) -> list[str]:
    """The files changed since ``before`` outside the allowed paths, by full path.

    ``allowed`` maps a repository to the paths, relative to it, that a run may
    change there; a repository it doesn't name may change nothing.
    """
    allowed = allowed or {}
    changed = []
    for repo, state in before.items():
        files = changed_files(state, tree_state(repo))
        for path in outside(files, allowed.get(repo, ())):
            changed.append((repo / path).as_posix())
    return changed


def read_events(text: str) -> list[dict]:
    """The events of ``codex exec --json``, one JSON object per line."""
    events = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"event line {number} is not JSON ({error})") from error
        if isinstance(event, dict):
            events.append(event)
    return events


def _items(events: Sequence[dict]) -> list[dict]:
    return [
        event["item"]
        for event in events
        if event.get("type") == "item.completed" and isinstance(event.get("item"), dict)
    ]


def thread_id(events: Sequence[dict]) -> str:
    """The main thread's ID, from the ``thread.started`` event."""
    for event in events:
        if event.get("type") == "thread.started" and event.get("thread_id"):
            return str(event["thread_id"])
    raise ValueError("no thread.started event")


def main_tokens(events: Sequence[dict]) -> dict[str, int]:
    """The main thread's tokens: the sum of the ``turn.completed`` usages."""
    usage: Counter[str] = Counter()
    for event in events:
        if event.get("type") == "turn.completed":
            counts = event.get("usage") or {}
            usage.update({k: v for k, v in counts.items() if isinstance(v, int)})
    return dict(usage)


def started_agents(events: Sequence[dict]) -> list[str]:
    """The thread IDs of the sub-agents the main thread started."""
    started = []
    for item in _items(events):
        if (
            item.get("type") == "collab_tool_call"
            and item.get("tool") == "spawn_agent"
            and item.get("status") == "completed"
        ):
            started += item.get("receiver_thread_ids") or []
    return started


def final_message(events: Sequence[dict]) -> str:
    """The run's last answer, or its last message when it gave no final answer."""
    messages = [item for item in _items(events) if item.get("type") == "agent_message"]
    finals = [item for item in messages if item.get("phase") == "final_answer"]
    last = (finals or messages or [{}])[-1]
    return str(last.get("text", ""))


@dataclass
class Session:
    """What one thread's session file holds that a run report uses."""

    path: Path
    thread_id: str = ""
    parent_id: str | None = None
    stamps: list[datetime] = field(default_factory=list)
    tokens: dict[str, int] = field(default_factory=dict)
    models: set[str] = field(default_factory=set)
    efforts: set[str] = field(default_factory=set)
    skills: set[str] = field(default_factory=set)
    tool_inputs: list[str] = field(default_factory=list)
    turn_efforts: dict[str, str] = field(default_factory=dict)
    own_turns: set[str] = field(default_factory=set)
    settings_efforts: set[str] = field(default_factory=set)

    def ran_at(self) -> list[str]:
        """The efforts the thread's own turns ran at, from their turn_context.

        Codex leaves the effort out of the main thread's turn_context and
        settings when it runs at the model's default; then the effort is the
        one its configuration_update names.
        """
        found = {self.turn_efforts[t] for t in self.own_turns if t in self.turn_efforts}
        return sorted(found or self.settings_efforts or self.efforts)

    def reasoning_tokens(self) -> int:
        """The thread's reasoning output tokens, from its last token_count."""
        return int(self.tokens.get("reasoning_output_tokens", 0))


def _parent(meta: dict) -> str | None:
    source = meta.get("source")
    if not isinstance(source, dict):
        return None
    spawn = (source.get("subagent") or {}).get("thread_spawn") or {}
    return spawn.get("parent_thread_id")


def _read_response_item(payload: dict, session: Session) -> None:
    kind = payload.get("type")
    if kind == "configuration_update":
        effort = (payload.get("reasoning") or {}).get("effort")
        if effort:
            session.efforts.add(str(effort))
    elif kind == "custom_tool_call":
        session.tool_inputs.append(str(payload.get("input", "")))
    elif kind == "function_call":
        session.tool_inputs.append(str(payload.get("arguments", "")))
    elif kind == "message":
        for part in payload.get("content") or []:
            text = str(part.get("text", ""))
            if text.startswith("<skill>") and "<name>" in text:
                session.skills.add(text.split("<name>", 1)[1].split("</name>", 1)[0])


def _read_turn_context(payload: dict, session: Session) -> None:
    if payload.get("model"):
        session.models.add(str(payload["model"]))
    if payload.get("turn_id") and payload.get("effort"):
        session.turn_efforts[str(payload["turn_id"])] = str(payload["effort"])


def _read_event(payload: dict, session: Session) -> None:
    kind = payload.get("type")
    if kind == "token_count":
        total = (payload.get("info") or {}).get("total_token_usage")
        session.tokens = total or session.tokens
    elif kind == "thread_settings_applied" and (
        payload.get("thread_id") == session.thread_id
    ):
        effort = (payload.get("thread_settings") or {}).get("reasoning_effort")
        if effort:
            session.settings_efforts.add(str(effort))


def _read_record(record: dict, session: Session) -> None:
    kind, payload = record.get("type"), record.get("payload") or {}
    if kind == "session_meta" and not session.thread_id:
        # A sub-agent's file also holds its parent's session_meta, second.
        session.thread_id = str(payload.get("id", ""))
        session.parent_id = _parent(payload)
    elif kind == "turn_context":
        _read_turn_context(payload, session)
    elif kind == "token_usage_record" and payload.get("thread_id") == (
        session.thread_id
    ):
        # One per model call of this thread: its turns are the thread's own.
        session.own_turns.add(str(payload.get("turn_id", "")))
    elif kind == "event_msg":
        _read_event(payload, session)
    elif kind == "response_item":
        _read_response_item(payload, session)


def read_session(path: Path) -> Session:
    """Read one session file (``rollout-*.jsonl``)."""
    session = Session(path)
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("timestamp"):
            stamp = str(record["timestamp"]).replace("Z", "+00:00")
            session.stamps.append(datetime.fromisoformat(stamp))
        _read_record(record, session)
    return session


def run_sessions(main_id: str, since: float, sessions_dir: Path) -> list[Session]:
    """The session files of the run whose main thread is ``main_id``.

    Only files written since ``since`` (a time.time()) are read. The main
    thread comes first, then its sub-agents and theirs.
    """
    recent = [
        read_session(path)
        for path in sorted(sessions_dir.rglob("rollout-*.jsonl"))
        if path.stat().st_mtime >= since - 1
    ]
    members = {main_id}
    grown = True
    while grown:
        new = {s.thread_id for s in recent if s.parent_id in members} - members
        members |= new
        grown = bool(new)
    found = [s for s in recent if s.thread_id in members]
    return sorted(found, key=lambda s: s.thread_id != main_id)


def most_at_once(sessions: Sequence[Session]) -> int:
    """The most sessions that ran at the same time, by their first and last stamps."""
    points = []
    for session in sessions:
        if session.stamps:
            points += [(min(session.stamps), 1), (max(session.stamps), -1)]
    running = peak = 0
    for _, step in sorted(points):
        running += step
        peak = max(peak, running)
    return peak


def summarize(
    events: Sequence[dict],
    since: float,
    copy_to: Path | None = None,
    sessions_dir: Path = SESSIONS,
) -> dict:
    """What a run did, for its report; copy its session files to ``copy_to``."""
    main_id = thread_id(events)
    sessions = run_sessions(main_id, since, sessions_dir)
    if copy_to is not None:
        copy_to.mkdir(parents=True, exist_ok=True)
        for session in sessions:
            shutil.copyfile(session.path, copy_to / session.path.name)
    subagents = [s for s in sessions if s.thread_id != main_id]
    sub_tokens: Counter[str] = Counter()
    for session in subagents:
        sub_tokens.update(session.tokens)
    inputs = [text for session in sessions for text in session.tool_inputs]
    main = main_tokens(events)
    return {
        "thread_id": main_id,
        "session_models": sorted({m for s in sessions for m in s.models}),
        "requested_effort": REASONING_EFFORT,
        "reasoning_effort": ", ".join(sorted({e for s in sessions for e in s.efforts})),
        "efforts": {
            "main": [e for s in sessions if s.thread_id == main_id for e in s.ran_at()],
            "subagents": [", ".join(s.ran_at()) or "unknown" for s in subagents],
        },
        "reasoning_tokens": {
            "main": main.get("reasoning_output_tokens", 0),
            "subagents": [s.reasoning_tokens() for s in subagents],
        },
        "tokens": {"main": main, "subagents": dict(sub_tokens)},
        "subagents_started": len(started_agents(events)),
        "subagent_sessions": len(subagents),
        "subagents_at_once": most_at_once(subagents),
        "skills_added": sorted({name for s in sessions for name in s.skills}),
        "account_plugins_opened": any(ACCOUNT_PLUGINS in text for text in inputs),
    }
