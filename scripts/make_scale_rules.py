"""Build a rules repository with 2,000 generated rules for the scale test.

Usage: uv run python scripts/make_scale_rules.py [--out FOLDER]

The folder (default build/scale-rules/) becomes a git repository whose root is
one rule set: codetenet-ruleset.toml and 2,000 rule files under rules/,
committed and tagged v1.0.0. A code repository names it as a source with
``git = "../scale-rules"`` when it sits next to it in build/.

The rules are spread evenly over Python, TypeScript and Java:

- 1,600 regex rules. Each forbids a call to one retired helper with a name of
  its own (``legacy_<area>_<n>(`` and similar), so its pattern matches nothing in
  the demo. The pattern matches the rule's Don't example and not its Do example,
  which calls the helper that replaced it, so ``codetenet rules lint`` passes.
- 400 AI rules. Each applies only under ``legacy/<area>-<n>/``, a folder the demo
  doesn't have, so no AI batch ever holds one.

The engine still loads, lints, lists and selects all 2,000 on every command, and
runs every regex rule of a changed file's language on its changed lines, which
is what the scale test measures.
"""

import argparse
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

import make_demo_repo

OUT = make_demo_repo.BUILD / "scale-rules"
TAG = "v1.0.0"
REGEX_RULES, AI_RULES = 1600, 400
RULES_PER_NAMESPACE = 50
MESSAGE = "Generated rule set for the scale test"
MANIFEST = "# 2,000 generated rules for CodeTenet's scale test. None is locked.\n"
AREAS = ("billing", "orders", "catalog", "accounts", "shipping")


@dataclass(frozen=True)
class Language:
    """How the generated rules of one language look."""

    id: str
    prefix: str
    fence: str
    old_call: str
    new_call: str
    pattern: str


LANGUAGES = (
    Language(
        "python",
        "py",
        "python",
        "total_cents = {name}(order)",
        "total_cents = {name}(order)",
        r"(?<![\w.]){name}\(",
    ),
    Language(
        "typescript",
        "ts",
        "ts",
        "const totalCents = {name}(cart);",
        "const totalCents = {name}(cart);",
        r"(?<![\w.]){name}\(",
    ),
    Language(
        "java",
        "java",
        "java",
        "long totalCents = Legacy.{name}(invoice);",
        "long totalCents = Pricing.{name}(invoice);",
        r"\bLegacy\.{name}\(",
    ),
)


def examples(language: Language, old: str, new: str) -> str:
    """The rule's ``## Don't`` and ``## Do`` sections: the old call and the new one."""
    dont = language.old_call.format(name=old)
    do = language.new_call.format(name=new)
    fence = language.fence
    return f"## Don't\n\n```{fence}\n{dont}\n```\n\n## Do\n\n```{fence}\n{do}\n```\n"


def split_evenly(total: int, parts: int) -> list[int]:
    """``total`` split into ``parts`` counts that differ by at most one."""
    return [
        total // parts + (1 if index < total % parts else 0) for index in range(parts)
    ]


def regex_rule(language: Language, number: int) -> tuple[str, str]:
    """The ID and file text of the regex rule ``number`` of ``language``."""
    area = AREAS[number % len(AREAS)]
    namespace = f"{language.prefix}-scale-{number // RULES_PER_NAMESPACE:02d}"
    rule_id = f"{namespace}/no-legacy-{area}-{number:04d}"
    old = f"legacy_{area}_{number:04d}"
    new = f"{area}_total_{number:04d}"
    pattern = language.pattern.format(name=old)
    text = f"""---
id: {rule_id}
title: Call {new} instead of the retired {old}
severity: should
languages: [{language.id}]
pattern: '{pattern}'
---

`{old}` was retired when the {area} totals moved to `{new}`. Call `{new}` instead.

## Why

`{old}` still rounds the old way, so its totals can differ from the {area} \
service's by a cent.

{examples(language, old, new)}"""
    return rule_id, text


def ai_rule(language: Language, number: int) -> tuple[str, str]:
    """The ID and file text of the AI rule ``number`` of ``language``."""
    area = AREAS[number % len(AREAS)]
    namespace = f"{language.prefix}-scale-ai-{number // RULES_PER_NAMESPACE:02d}"
    rule_id = f"{namespace}/{area}-module-{number:04d}-uses-its-client"
    folder = f"legacy/{area}-{number:04d}"
    old = f"legacy_{area}_{number:04d}"
    new = f"{area}_total_{number:04d}"
    text = f"""---
id: {rule_id}
title: Code in {folder} gets {area} totals through its client
severity: should
languages: [{language.id}]
paths: ["{folder}/**"]
---

Code in `{folder}/` gets {area} totals from the {area} client's `{new}`, never \
from the retired `{old}` or by adding up lines itself. Reading a total that a \
caller passed in doesn't break the rule.

## Why

The {area} client applies the current rounding and discounts, so every module \
shows the same total.

{examples(language, old, new)}"""
    return rule_id, text


def generated_rules() -> list[tuple[str, str]]:
    """The 2,000 rules as (ID, file text) pairs, spread evenly over the languages."""
    rules = []
    regex_counts = split_evenly(REGEX_RULES, len(LANGUAGES))
    ai_counts = split_evenly(AI_RULES, len(LANGUAGES))
    for language, regex_count, ai_count in zip(
        LANGUAGES, regex_counts, ai_counts, strict=True
    ):
        rules += [regex_rule(language, number) for number in range(regex_count)]
        rules += [ai_rule(language, number) for number in range(ai_count)]
    return rules


def build(out: Path) -> int:
    """Build the rules repository in ``out``, tagged v1.0.0; return the rule count."""
    rules = generated_rules()
    make_demo_repo.prepare_out(out)
    make_demo_repo.init_repo(out)
    (out / "codetenet-ruleset.toml").write_text(
        MANIFEST, encoding="utf-8", newline="\n"
    )
    for rule_id, text in rules:
        path = out / "rules" / f"{rule_id}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    make_demo_repo.commit_all(out, MESSAGE)
    make_demo_repo.git(out, "tag", TAG)
    return len(rules)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out", type=Path, default=OUT, help="folder to build (default: %(default)s)"
    )
    args = parser.parse_args()
    if shutil.which("git") is None:
        print("git is not installed or not on the PATH.", file=sys.stderr)
        return 2
    count = build(args.out)
    print(f"Built {args.out} with {count} rules, tagged {TAG}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
