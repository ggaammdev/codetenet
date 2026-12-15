"""Smoke test for scripts/score.py with a handcrafted report."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("score", ROOT / "scripts" / "score.py")
score = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(score)

KEY = score.load_expected(ROOT / "demo" / "expected.json")


def finding(entry, rule_id=None, line_offset=0, file=None):
    return {
        "rule_id": rule_id or entry.get("rule_id") or entry["looks_like"],
        "file": file or entry["file"],
        "line": entry["line"] + line_offset,
        "quote": "x",
        "explanation": "x",
    }


def handcrafted_report():
    violations = KEY["violations"]
    return [
        finding(violations[0]),
        finding(violations[1], line_offset=2, file="./" + violations[1]["file"]),
        finding(violations[1], line_offset=1),  # second finding for one violation
        finding(violations[2], line_offset=3),  # too far away
        finding(KEY["traps"][0]),
        finding(KEY["old_violations"][0]),
        finding(KEY["allowed"][0]),
    ]


def test_score_counts_each_group(tmp_path):
    report = tmp_path / "run-1.json"
    report.write_text(json.dumps({"findings": handcrafted_report()}), "utf-8")
    summary = score.score_files([report])
    row = summary["reports"][0]
    assert row["matched"] == 2
    assert row["found_pct"] == round(200 / len(KEY["violations"]), 1)
    assert row["correct_pct"] == round(200 / 7, 1)
    assert (row["traps"], row["old"], row["allowed"]) == (1, 1, 1)
    assert (row["duplicates"], row["other"]) == (1, 1)
    assert summary["agreement_pct"] is None


def test_agreement_and_two_argument_form(tmp_path, capsys):
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    first.write_text(json.dumps(handcrafted_report()), "utf-8")
    second.write_text(json.dumps(handcrafted_report()[:2]), "utf-8")
    summary = score.score_files([first, second])
    # a.json has 6 keys (the duplicate collapses), b.json the first 2 of them.
    assert summary["agreement_pct"] == round(200 / 6, 1)
    expected = str(ROOT / "demo" / "expected.json")
    assert score.main([str(first), expected]) == 0
    assert "correct %" in capsys.readouterr().out


def test_absolute_paths_need_repo_root(tmp_path):
    entry = KEY["violations"][0]
    root = "C:\\work\\demo-repo"
    report = tmp_path / "run-1.json"
    absolute = finding(entry, file=root + "\\" + entry["file"].replace("/", "\\"))
    report.write_text(json.dumps([absolute]), encoding="utf-8")
    assert score.main([str(report)]) == 2
    summary = score.score_files([report], repo_root=root)
    assert summary["reports"][0]["matched"] == 1


def test_hard_traps_and_allowed_lines_are_left_out(tmp_path):
    report = tmp_path / "run-1.json"
    findings = [*handcrafted_report(), finding(KEY["hard_traps"][0])]
    report.write_text(json.dumps(findings), "utf-8")
    summary = score.score_files([report])
    row = summary["reports"][0]
    # The hard trap is counted on its own and left out of findings and correct.
    assert (row["hard_traps"], row["findings"]) == (1, 7)
    assert [trap["reported_in"] for trap in summary["hard_traps"]] == [1, 0, 0, 0, 0, 0]
    row = score.score_files([report], leave_out_allowed=True)["reports"][0]
    assert (row["allowed"], row["findings"]) == (1, 6)
    assert row["correct_pct"] == round(200 / 6, 1)


def test_findings_on_extra_rules_are_wrong_and_listed(tmp_path):
    extra_ids = score.load_extra_rules(score.DEFAULT_EXTRA_RULES)
    assert len(extra_ids) == 24
    hard_trap = KEY["hard_traps"][0]
    findings = [
        finding(KEY["violations"][0]),
        # On a hard trap's line, but its rule is an extra rule: still wrong.
        finding(hard_trap, rule_id="py-typing/annotated-signatures"),
        finding(KEY["violations"][1], rule_id="py-time/utc-aware-datetimes"),
    ]
    report = tmp_path / "run-1.json"
    report.write_text(json.dumps(findings), "utf-8")
    plain = score.score_files([report], leave_out_allowed=True)
    assert "extra_rules" not in plain and "extra_rules" not in plain["reports"][0]
    summary = score.score_files(
        [report], leave_out_allowed=True, extra_rules=score.DEFAULT_EXTRA_RULES
    )
    row = summary["reports"][0]
    assert (row["matched"], row["findings"], row["extra_rules"]) == (1, 3, 2)
    assert row["correct_pct"] == round(100 / 3, 1)
    assert (row["hard_traps"], row["other"]) == (0, 0)
    assert [(f["rule_id"], f["line"]) for f in summary["extra_rules"]] == [
        ("py-typing/annotated-signatures", hard_trap["line"]),
        ("py-time/utc-aware-datetimes", KEY["violations"][1]["line"]),
    ]
    assert "findings on extra rules (all wrong): 2" in score.format_table(summary)
