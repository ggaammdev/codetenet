"""Score check reports against the demo's answer key.

Usage:
    uv run python scripts/score.py REPORT.json... [--expected KEY.json] [--json]
        [--repo-root DIR] [--leave-out-allowed] [--extra-rules [DIR]]
    uv run python scripts/score.py REPORT.json KEY.json

The answer key defaults to demo/expected.json. Without --expected, a last
positional argument whose file name ends in ``expected.json`` is taken as the
key, so the two-argument form ``score.py <report.json> <expected.json>`` works.

A report is a JSON list of findings, or a JSON object with a ``findings`` list.
Each finding has ``rule_id``, ``file`` and ``line`` (``quote`` and
``explanation`` are ignored here). File paths are compared with forward slashes
and without a leading ``./``. They must be relative to the repository root;
with --repo-root, absolute paths under that folder are made relative to it, and
any other absolute path is an error.

Matching. A finding matches a planted violation of the key when the rule ID
and the file are equal and the lines differ by at most 2. Each violation
matches at most one finding and each finding at most one violation; pairs are
taken greedily, closest lines first.

Per report:
- found: matched violations as a percent of all planted violations;
- correct: matched findings as a percent of all reported findings
  (n/a for an empty report);
- traps: unmatched findings in the same file and within 2 lines of a trap,
  for any rule;
- hard_traps: the same for the key's harder traps (``hard_traps``);
- old: unmatched findings with the rule and file of an old violation (in code
  the change didn't touch) and within 2 lines of it;
- allowed: the same for the lines with a ``codetenet: allow`` comment;
- duplicates: other unmatched findings with the rule and file of a violation
  that another finding already matched, within 2 lines of it;
- other: every other unmatched finding (other false positives).
Each unmatched finding is counted once, in the first of these groups it fits.

Extra rules. With --extra-rules, the rules of a rule set that the demo change
follows (default demo/extra-rules/, the scale test's extra rules) form one
more group, extra_rules, checked before all the others: a finding on one of
those rules is always wrong, wherever it is. It counts against correct and is
never left out, and the summary lists each one with its report.

Left out. Findings on hard traps are counted only under hard_traps: they are
left out of findings, correct and agreement, because the hard traps are not
part of the comparison with the baseline. With --leave-out-allowed, findings on
allowed lines are left out the same way (still counted under allowed), because
a plain review has no allowed-exception convention. The summary also says, for
each hard trap, in how many reports it was reported.

Agreement, with several reports. Every finding gets a key
(rule ID, file, anchor). The anchor is the planted violation it matched, else
the closest planted violation with its rule and file within 2 lines (so a
duplicate finding shares its violation's key), else a line cluster: the
remaining lines of all reports with the same rule and file, sorted, where a
gap of more than 2 lines starts a new cluster. Each report gives a set of keys
(duplicates collapse). Agreement is the number of keys found in every report,
as a percent of the number of keys found in any report.
"""

import argparse
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EXPECTED = ROOT / "demo" / "expected.json"
DEFAULT_EXTRA_RULES = ROOT / "demo" / "extra-rules"
LINE_TOLERANCE = 2

Key = tuple[str, str, str]


@dataclass(frozen=True)
class Finding:
    """The parts of a reported finding that scoring uses."""

    rule_id: str
    file: str
    line: int


@dataclass
class Score:
    """The score of one report."""

    name: str
    findings: int
    matched: int
    planted: int
    found_pct: float
    correct_pct: float | None
    traps: int
    old: int
    allowed: int
    duplicates: int
    other: int
    hard_traps: int = 0
    extra_rules: int = 0
    keys: list[Key] = field(default_factory=list, repr=False)
    unanchored: list[Finding] = field(default_factory=list, repr=False)
    hard_trap_hits: set[int] = field(default_factory=set, repr=False)
    extra_findings: list[Finding] = field(default_factory=list, repr=False)


def _is_absolute(path: str) -> bool:
    return path.startswith("/") or PureWindowsPath(path).is_absolute()


def normalise_path(path: str, repo_root: str | None = None) -> str:
    """Forward slashes, no leading ``./``, relative to ``repo_root``.

    An absolute path is made relative to ``repo_root``; without ``repo_root``,
    or outside it, it raises ValueError.
    """
    path = path.strip().replace("\\", "/")
    if _is_absolute(path):
        root = None if repo_root is None else repo_root.replace("\\", "/").rstrip("/")
        if root is None or not path.startswith(root + "/"):
            hint = "pass --repo-root" if root is None else f"it is not under {root}"
            raise ValueError(
                f"the file path {path} is absolute; paths must be relative to the "
                f"repository root ({hint})"
            )
        path = path[len(root) + 1 :]
    while path.startswith("./"):
        path = path[2:]
    return path


def load_findings(data: object, repo_root: str | None = None) -> list[Finding]:
    """Read findings from a parsed report: a list or an object with ``findings``."""
    if isinstance(data, dict):
        data = data.get("findings")
    if not isinstance(data, list):
        raise ValueError("a report must be a list of findings or have a findings list")
    findings = []
    for item in data:
        if not isinstance(item, dict):
            raise ValueError(f"a finding must be an object, got {item!r}")
        findings.append(
            Finding(
                rule_id=str(item["rule_id"]).strip(),
                file=normalise_path(str(item["file"]), repo_root),
                line=int(item["line"]),
            )
        )
    return findings


def load_report(path: Path, repo_root: str | None = None) -> list[Finding]:
    """Load the findings of one report file."""
    return load_findings(json.loads(path.read_text(encoding="utf-8")), repo_root)


def load_extra_rules(rule_set: Path = DEFAULT_EXTRA_RULES) -> frozenset[str]:
    """The IDs of the rules in a rule set folder: their paths under rules/."""
    rules = rule_set / "rules"
    if not rules.is_dir():
        raise ValueError(f"{rule_set} is not a rule set: it has no rules/ folder")
    return frozenset(
        path.relative_to(rules).with_suffix("").as_posix()
        for path in rules.rglob("*.md")
    )


def load_expected(path: Path = DEFAULT_EXPECTED) -> dict[str, list[dict]]:
    """Load the answer key with normalised file paths."""
    key = json.loads(path.read_text(encoding="utf-8"))
    for group in ("violations", "traps", "allowed", "old_violations", "hard_traps"):
        key.setdefault(group, [])
        for entry in key[group]:
            entry["file"] = normalise_path(entry["file"])
    return key


def _near(finding: Finding, entry: dict, same_rule: bool) -> bool:
    if finding.file != entry["file"]:
        return False
    if same_rule and finding.rule_id != entry.get("rule_id"):
        return False
    return abs(finding.line - int(entry["line"])) <= LINE_TOLERANCE


def match(findings: list[Finding], violations: list[dict]) -> dict[int, int]:
    """Greedy one-to-one matching: finding index -> violation index."""
    pairs = sorted(
        (abs(finding.line - int(violation["line"])), v, f)
        for f, finding in enumerate(findings)
        for v, violation in enumerate(violations)
        if _near(finding, violation, same_rule=True)
    )
    matched: dict[int, int] = {}
    used: set[int] = set()
    for _, v, f in pairs:
        if f not in matched and v not in used:
            matched[f] = v
            used.add(v)
    return matched


def classify(finding: Finding, key: dict, matched_violations: list[dict]) -> str:
    """The group of an unmatched finding: traps, hard_traps, old, allowed,
    duplicates or other."""
    for name in ("traps", "hard_traps"):
        if any(_near(finding, trap, same_rule=False) for trap in key[name]):
            return name
    groups = (
        ("old", key["old_violations"]),
        ("allowed", key["allowed"]),
        ("duplicates", matched_violations),
    )
    for name, entries in groups:
        if any(_near(finding, entry, same_rule=True) for entry in entries):
            return name
    return "other"


def _nearest_violation(finding: Finding, violations: list[dict]) -> int | None:
    """The index of the closest violation with the finding's rule and file."""
    near = [
        (abs(finding.line - int(violation["line"])), v)
        for v, violation in enumerate(violations)
        if _near(finding, violation, same_rule=True)
    ]
    return min(near)[1] if near else None


def _percent(part: int, whole: int) -> float | None:
    return round(100.0 * part / whole, 1) if whole else None


def _hard_trap_hits(findings: list[Finding], key: dict) -> set[int]:
    """The indexes of the hard traps that these findings report."""
    return {
        index
        for index, trap in enumerate(key["hard_traps"])
        for finding in findings
        if _near(finding, trap, same_rule=False)
    }


def score_report(
    findings: list[Finding],
    key: dict,
    name: str = "report",
    leave_out_allowed: bool = False,
    extra_rules: frozenset[str] = frozenset(),
) -> Score:
    """Score one report's findings against the answer key.

    A finding on one of ``extra_rules`` is wrong wherever it is (see the docstring).
    """
    violations = key["violations"]
    matched = match(findings, violations)
    matched_violations = [violations[v] for v in matched.values()]
    counts = dict.fromkeys(
        ("traps", "hard_traps", "old", "allowed", "duplicates", "other"), 0
    )
    left_out_groups = {"hard_traps", "allowed"} if leave_out_allowed else {"hard_traps"}
    unmatched, left_out, extra = [], [], []
    for index, finding in enumerate(findings):
        if index in matched:
            continue
        if finding.rule_id in extra_rules:
            extra.append(finding)
            unmatched.append(finding)
            continue
        group = classify(finding, key, matched_violations)
        counts[group] += 1
        (left_out if group in left_out_groups else unmatched).append(finding)
    keys = [
        (findings[f].rule_id, findings[f].file, f"violation-{v}")
        for f, v in matched.items()
    ]
    unanchored = []
    for finding in unmatched:
        nearest = _nearest_violation(finding, violations)
        if nearest is None:
            unanchored.append(finding)
        else:
            keys.append((finding.rule_id, finding.file, f"violation-{nearest}"))
    kept = len(matched) + len(unmatched)
    return Score(
        name=name,
        findings=kept,
        matched=len(matched),
        planted=len(violations),
        found_pct=_percent(len(matched), len(violations)) or 0.0,
        correct_pct=_percent(len(matched), kept),
        keys=keys,
        unanchored=unanchored,
        hard_trap_hits=_hard_trap_hits(left_out, key),
        extra_rules=len(extra),
        extra_findings=extra,
        **counts,
    )


def _cluster_keys(scores: list[Score]) -> list[set[Key]]:
    """Each report's key set, with unmatched findings anchored to line clusters."""
    lines: dict[tuple[str, str], set[int]] = {}
    for score in scores:
        for finding in score.unanchored:
            lines.setdefault((finding.rule_id, finding.file), set()).add(finding.line)
    anchor: dict[tuple[str, str, int], str] = {}
    for (rule_id, file), values in lines.items():
        start = previous = None
        for line in sorted(values):
            if previous is None or line - previous > LINE_TOLERANCE:
                start = line
            anchor[(rule_id, file, line)] = f"lines-from-{start}"
            previous = line
    return [
        set(score.keys)
        | {
            (f.rule_id, f.file, anchor[(f.rule_id, f.file, f.line)])
            for f in score.unanchored
        }
        for score in scores
    ]


def agreement(scores: list[Score]) -> float | None:
    """Percent of finding keys that appear in every report (see the docstring)."""
    if len(scores) < 2:
        return None
    key_sets = _cluster_keys(scores)
    union = set().union(*key_sets)
    common = set.intersection(*key_sets)
    return _percent(len(common), len(union)) if union else 100.0


def summarise(
    scores: list[Score], key: dict | None = None, extra_rules: bool = False
) -> dict:
    """Per-report scores, their average, the agreement and the hard traps.

    With ``extra_rules``, each row has an ``extra_rules`` count and the summary
    lists the findings on extra rules (``extra_rules``); without, neither is there.
    """
    rows = []
    for score in scores:
        row = asdict(score)
        del row["keys"], row["unanchored"], row["hard_trap_hits"]
        del row["extra_findings"]
        if not extra_rules:
            del row["extra_rules"]
        rows.append(row)
    columns = _columns(extra_rules)
    average = {column: _mean([row[column] for row in rows]) for _, column in columns}
    hard_traps = [
        {**trap, "reported_in": sum(index in s.hard_trap_hits for s in scores)}
        for index, trap in enumerate((key or {}).get("hard_traps", []))
    ]
    summary = {
        "reports": rows,
        "average": average,
        "agreement_pct": agreement(scores),
        "hard_traps": hard_traps,
    }
    if extra_rules:
        summary["extra_rules"] = [
            {"report": score.name, **asdict(finding)}
            for score in scores
            for finding in score.extra_findings
        ]
    return summary


def _mean(values: list[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    return round(sum(present) / len(present), 1) if present else None


COLUMNS = (
    ("findings", "findings"),
    ("matched", "matched"),
    ("found %", "found_pct"),
    ("correct %", "correct_pct"),
    ("traps", "traps"),
    ("old", "old"),
    ("allowed", "allowed"),
    ("dup", "duplicates"),
    ("other", "other"),
    ("hard", "hard_traps"),
)
EXTRA_COLUMN = ("extra", "extra_rules")


def _columns(extra_rules: bool) -> tuple[tuple[str, str], ...]:
    return (*COLUMNS, EXTRA_COLUMN) if extra_rules else COLUMNS


def format_table(summary: dict) -> str:
    """A plain-text table of a summary from ``summarise``."""
    rows = [(row["name"], row) for row in summary["reports"]]
    if len(rows) > 1:
        rows.append(("average", summary["average"]))
    columns = _columns("extra_rules" in summary)
    width = max(len("report"), *(len(name) for name, _ in rows))
    header = "report".ljust(width) + "".join(f"  {t:>9}" for t, _ in columns)
    lines = [header, "-" * len(header)]
    for name, row in rows:
        cells = "".join(f"  {_cell(row[column]):>9}" for _, column in columns)
        lines.append(name.ljust(width) + cells)
    planted = summary["reports"][0]["planted"] if summary["reports"] else 0
    lines.append(f"planted violations: {planted}")
    if summary["agreement_pct"] is not None:
        lines.append(f"agreement: {summary['agreement_pct']}%")
    lines += _hard_trap_lines(summary.get("hard_traps", []), len(summary["reports"]))
    if "extra_rules" in summary:
        lines += _extra_rule_lines(summary["extra_rules"])
    return "\n".join(lines)


def _extra_rule_lines(findings: list[dict]) -> list[str]:
    """One line per finding on an extra rule: report, rule, file and line."""
    lines = [f"findings on extra rules (all wrong): {len(findings)}"]
    for finding in findings:
        where = f"{finding['file']}:{finding['line']}"
        lines.append(f"  {finding['report']}: {finding['rule_id']} at {where}")
    return lines


def _hard_trap_lines(hard_traps: list[dict], reports: int) -> list[str]:
    """One line per hard trap: where it is and in how many reports it was reported."""
    if not hard_traps:
        return []
    hit = sum(trap["reported_in"] > 0 for trap in hard_traps)
    lines = [f"hard traps reported: {hit} of {len(hard_traps)}"]
    for trap in hard_traps:
        where = f"{trap['file'].rsplit('/', 1)[-1]}:{trap['line']}"
        lines.append(
            f"  {where} ({trap['looks_like']}): "
            f"reported in {trap['reported_in']} of {reports}"
        )
    return lines


def _cell(value: float | int | None) -> str:
    return "n/a" if value is None else str(value)


def score_files(
    reports: list[Path],
    expected: Path = DEFAULT_EXPECTED,
    repo_root: str | None = None,
    leave_out_allowed: bool = False,
    extra_rules: Path | None = None,
) -> dict:
    """Load and score report files; return the summary.

    ``extra_rules`` is a rule set folder whose rules the change follows.
    """
    key = load_expected(expected)
    extra = frozenset() if extra_rules is None else load_extra_rules(extra_rules)
    scores = [
        score_report(
            load_report(path, repo_root), key, path.name, leave_out_allowed, extra
        )
        for path in reports
    ]
    return summarise(scores, key, extra_rules is not None)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="+", type=Path, help="report files")
    parser.add_argument("--expected", type=Path, help="answer key")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument(
        "--repo-root",
        help="strip this folder from absolute file paths in the reports",
    )
    parser.add_argument(
        "--leave-out-allowed",
        action="store_true",
        help="leave findings on allowed lines out of findings, correct and agreement",
    )
    parser.add_argument(
        "--extra-rules",
        nargs="?",
        type=Path,
        const=DEFAULT_EXTRA_RULES,
        metavar="DIR",
        help="count findings on the rules of this rule set as wrong and list them "
        "(default: demo/extra-rules)",
    )
    args = parser.parse_args(argv)
    if args.expected is None:
        last = args.paths[-1]
        if len(args.paths) > 1 and last.name.endswith("expected.json"):
            args.expected, args.paths = last, args.paths[:-1]
        else:
            args.expected = DEFAULT_EXPECTED
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        summary = score_files(
            args.paths,
            args.expected,
            args.repo_root,
            args.leave_out_allowed,
            args.extra_rules,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"score.py: {error}", file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2) if args.json else format_table(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
