#!/usr/bin/env python3
"""issue-templates: check and design GitHub issue forms.

  issue-templates lint   [DIR]                  check forms against GitHub's rules
  issue-templates fields FORM.yml              show what a form asks for
  issue-templates scaffold KIND --out DIR      write a starter form
  issue-templates preview FORM.yml             show the chooser and each field

`lint` checks a form against the rules GitHub enforces when a form is
saved, so a broken form is caught here rather than by a contributor.
`scaffold` writes a starter form of the given kind.
`preview` shows what a contributor sees: the chooser entry, then each
field in order.

Exit codes
  0  success
  1  the action failed (message on stderr)
  2  bad arguments
  3  a form was invalid
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from issue_form import (  # noqa: E402
    TemplateError,
    _load_yaml,
    collect_fields,
    parse_form,
)

ISSUE_TEMPLATE_DIR = ".github/ISSUE_TEMPLATE"

# The kinds a repo can ask for. A repo usually wants a bug report and a
# feature request, and sometimes a discussion or a support question.
KINDS = {
    "bug": {
        "filename": "bug_report.yml",
        "name": "Bug report",
        "description": "Report a reproducible problem",
        "fields": [
            ("textarea", "problem", "Describe the bug", True,
             "A clear and concise description of what the bug is."),
            ("input", "version", "Version", True,
             "The exact version, commit, or release you are running."),
            ("textarea", "steps", "Steps to reproduce", True,
             "Numbered steps, starting from a clean state."),
            ("textarea", "expected", "Expected behavior", True, None),
            ("textarea", "actual", "What actually happened", False, None),
        ],
    },
    "feature": {
        "filename": "feature_request.yml",
        "name": "Feature request",
        "description": "Suggest an idea or improvement",
        "fields": [
            ("textarea", "problem", "What problem would this solve?", True,
             "Describe the problem you are trying to solve, not the solution."),
            ("textarea", "proposal", "What would you like to happen?", True, None),
            ("textarea", "alternatives", "Alternatives you have considered", False, None),
        ],
    },
}


def _lint_form(path: Path) -> list[str]:
    """Return the problems with one form. An empty list means it is valid."""
    problems: list[str] = []
    try:
        data = _load_yaml(path)
    except TemplateError as exc:
        return [str(exc)]

    # config.yml is not a form. It sets the chooser and the contact links.
    if "body" not in data:
        problems.extend(_lint_config(data))
        return problems

    # parse_form raises on the first hard error. Report it and stop, so the
    # message is the specific rule that broke rather than a generic failure.
    try:
        parse_form(data)
    except TemplateError as exc:
        problems.append(str(exc))
        return problems

    labels = data.get("labels")
    if labels is not None and not isinstance(labels, (list, str)):
        problems.append("labels must be a list, or a single label as a string")

    assignees = data.get("assignees")
    if assignees is not None and not isinstance(assignees, (list, str)):
        problems.append("assignees must be a list, or a single assignee as a string")

    return problems


def _lint_config(data: dict[str, Any]) -> list[str]:
    """Check the keys of a config.yml, which is not an issue form."""
    problems: list[str] = []
    unknown = set(data) - {"blank_issues_enabled", "contact_links"}
    if unknown:
        problems.append(f"unknown key(s): {', '.join(sorted(unknown))}")

    blank = data.get("blank_issues_enabled")
    if blank is not None and not isinstance(blank, bool):
        problems.append("blank_issues_enabled must be true or false")

    contacts = data.get("contact_links")
    if contacts is not None:
        if not isinstance(contacts, list):
            problems.append("contact_links must be a list")
        else:
            for index, link in enumerate(contacts):
                if not isinstance(link, dict):
                    problems.append(f"contact_links[{index}] must be a mapping")
                    continue
                for key in ("name", "url", "about"):
                    if key not in link:
                        problems.append(f"contact_links[{index}]: missing '{key}'")
                url = link.get("url")
                if isinstance(url, str) and "OWNER/REPO" in url:
                    problems.append(
                        f"contact_links[{index}]: the url still has the OWNER/REPO placeholder"
                    )
    return problems


def _cmd_lint(args: argparse.Namespace) -> int:
    root = Path(args.dir)
    if not root.exists():
        print(f"error: {root} does not exist", file=sys.stderr)
        return 2

    forms = sorted(
        p for p in root.iterdir() if p.suffix in {".yml", ".yaml"}
    )
    if not forms:
        print(f"No issue forms found in {root}.")
        return 0

    failed = 0
    for form in forms:
        problems = _lint_form(form)
        if problems:
            failed += 1
            print(f"FAIL {form.name}")
            for problem in problems:
                print(f"  - {problem}")
        else:
            print(f"ok   {form.name}")

    if failed:
        print(f"\n{failed} of {len(forms)} form(s) have problems.")
        return 3
    print(f"\nAll {len(forms)} form(s) are valid.")
    return 0


def _cmd_fields(args: argparse.Namespace) -> int:
    data = _load_yaml(Path(args.form))
    items = parse_form(data)
    fields = collect_fields(items)
    if args.json:
        print(json.dumps({"template": args.form, "fields": fields}, indent=2))
        return 0
    print(f"Template: {data.get('name')}")
    print(f"Description: {data.get('description')}")
    if data.get("title"):
        print(f"Title prefix: {data['title']}")
    if data.get("labels"):
        print(f"Labels: {', '.join(str(x) for x in data['labels'])}")
    print()
    for field in fields:
        key = field["id"] or field["label"]
        required = "required" if field["required"] else "optional"
        print(f"- {key} [{field['type']}, {required}] {field['label']}")
        if field.get("description"):
            for line in field["description"].splitlines():
                print(f"    {line}")
        if field.get("options"):
            print(f"    options: {', '.join(field['options'])}")
    return 0


def _cmd_preview(args: argparse.Namespace) -> int:
    path = Path(args.form)
    data = _load_yaml(path)
    items = parse_form(data)

    print("What a contributor sees")
    print("=" * 60)
    print()
    print(f"Title:    {data.get('name')}")
    print(f"About:    {data.get('description')}")
    if data.get("title"):
        print(f"Prefixed: {data['title']}")
    print()
    print("-" * 60)
    for item in items:
        ftype = item.get("type")
        attributes = item.get("attributes") or {}
        if ftype == "markdown":
            print()
            print(attributes.get("value", "").rstrip())
            print("-" * 60)
            continue
        label = attributes.get("label")
        required = " (required)" if (item.get("validations") or {}).get("required") else ""
        print()
        print(f"{label}{required}")
        if attributes.get("description"):
            print(f"  {attributes['description'].strip()}")
        if ftype == "dropdown":
            print(f"  [ ] {attributes.get('label')} -> one of:")
            for option in attributes.get("options") or []:
                print(f"      - {option}")
        elif ftype == "checkboxes":
            for option in attributes.get("options") or []:
                print(f"      [ ] {option.get('label')}")
        else:
            print(f"  [ ] {attributes.get('placeholder', '(free text)')}")
    print()
    print("=" * 60)
    print(f"Posted to: {path}")
    return 0


def _scaffold_yaml(kind: str) -> str:
    spec = KINDS[kind]
    lines = [
        f"name: {spec['name']}",
        f"description: {spec['description']}",
        "body:",
    ]
    for ftype, fid, label, required, description in spec["fields"]:
        lines.append(f"  - type: {ftype}")
        lines.append(f"    id: {fid}")
        lines.append("    attributes:")
        lines.append(f"      label: {label}")
        if description:
            lines.append(f"      description: {description}")
        if required:
            lines.append("    validations:")
            lines.append("      required: true")
    return "\n".join(lines) + "\n"


def _cmd_scaffold(args: argparse.Namespace) -> int:
    if args.kind not in KINDS:
        print(f"error: unknown kind {args.kind!r}; pick one of {', '.join(KINDS)}", file=sys.stderr)
        return 2

    spec = KINDS[args.kind]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / spec["filename"]
    if target.exists() and not args.force:
        print(f"error: {target} already exists (use --force to overwrite)", file=sys.stderr)
        return 1
    target.write_text(_scaffold_yaml(args.kind), encoding="utf-8")

    print(f"wrote {target}")
    print()
    print("Next steps:")
    print("  1. Adjust the fields to what your project actually needs.")
    print("  2. Add a config.yml with blank_issues_enabled and contact_links.")
    print(f"  3. Check it: python3 {os.path.basename(__file__)} lint {out_dir}")
    print(f"  4. Look at it: python3 {os.path.basename(__file__)} preview {target}")
    return 0


def _cmd_scaffold_config(args: argparse.Namespace) -> int:
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "config.yml"
    if target.exists() and not args.force:
        print(f"error: {target} already exists (use --force to overwrite)", file=sys.stderr)
        return 1
    target.write_text(
        "blank_issues_enabled: true\n"
        "contact_links:\n"
        "  - name: Known issues\n"
        "    url: https://github.com/OWNER/REPO/issues?q=is%3Aissue+is%3Aopen\n"
        "    about: Search open issues first. Your report may already be tracked.\n",
        encoding="utf-8",
    )
    print(f"wrote {target}")
    print()
    print("Replace OWNER/REPO with the target repository.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="issue-templates", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_lint = sub.add_parser("lint", help="check forms against GitHub's rules")
    p_lint.add_argument("dir", nargs="?", default=ISSUE_TEMPLATE_DIR)
    p_lint.set_defaults(func=_cmd_lint)

    p_fields = sub.add_parser("fields", help="show what a form asks for")
    p_fields.add_argument("form")
    p_fields.add_argument("--json", action="store_true")
    p_fields.set_defaults(func=_cmd_fields)

    p_preview = sub.add_parser("preview", help="show what a contributor sees")
    p_preview.add_argument("form")
    p_preview.set_defaults(func=_cmd_preview)

    p_scaffold = sub.add_parser("scaffold", help="write a starter form")
    p_scaffold.add_argument("kind", choices=sorted(KINDS))
    p_scaffold.add_argument("--out", default=ISSUE_TEMPLATE_DIR)
    p_scaffold.add_argument("--force", action="store_true")
    p_scaffold.set_defaults(func=_cmd_scaffold)

    p_config = sub.add_parser("scaffold-config", help="write a starter config.yml")
    p_config.add_argument("--out", default=ISSUE_TEMPLATE_DIR)
    p_config.add_argument("--force", action="store_true")
    p_config.set_defaults(func=_cmd_scaffold_config)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except TemplateError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
