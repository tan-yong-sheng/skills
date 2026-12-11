#!/usr/bin/env python3
"""issue-create: create a GitHub issue from a form, a template, or a draft.

  issue-create list                    [--repo OWNER/REPO]
  issue-create fields <template.yml>   [--repo OWNER/REPO]
  issue-create create --title "..." [--body-file FILE | --body "..." | --from-form FORM.yml]
  issue-create create --from-form FORM.yml --field id=value [--field id=value ...]
  issue-create create ... --dry-run
  issue-create create ... --yes
  issue-create show <number>           [--repo OWNER/REPO]

`list` shows the issue forms the repository offers.
`fields` shows what one form asks for.
`create` prints the draft and posts nothing. It posts only with `--yes`,
and then prints the new issue's URL.
`show` prints an existing issue's title, body, labels and URL.

POSTING IS IRREVERSIBLE. `create` never posts unless you pass `--yes`, so
the safe path is the default. Read the printed draft before adding
`--yes`. A posted issue is public and notifies watchers; it must not be
created to "see what happens". `--dry-run` is accepted as an explicit
way to say the same thing.

WHY A SCRIPT
`gh issue create` cannot fill a YAML issue form: it has no --field flag, and
its --template flag only understands legacy Markdown templates. So this
script renders the body itself (see issue_form.py) and posts it with
--body-file. It also refuses to post until the form's required fields are
filled, so a half-answered issue never reaches the tracker.

Exit codes
  0  success
  1  the action failed (message on stderr)
  2  bad arguments
  3  a template or form was invalid
  4  a required field was missing (nothing was posted)
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# The form library is owned by the issue-templates skill, which ships the
# same forms this skill fills. It is imported from the sibling directory so
# both skills have one copy of the rendering rules.
#
# The sibling has shipped under two names ("issue-templates" and
# "github-issue-templates"), so both are tried. A missing library is a hard
# error below, not a silent fallback to a second rendering implementation.
_SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LIB_CANDIDATES = [
    os.path.join(_SKILL_ROOT, "..", name, "scripts")
    for name in ("issue-templates", "github-issue-templates")
]
_LIB = next(
    (os.path.abspath(p) for p in _LIB_CANDIDATES if os.path.isfile(os.path.join(p, "issue_form.py"))),
    None,
)
if _LIB is None:
    sys.exit(
        "issue_create.py: cannot find issue_form.py. Expected it in "
        + " or ".join(os.path.abspath(p) for p in _LIB_CANDIDATES)
    )
sys.path.insert(0, _LIB)

from issue_form import (  # noqa: E402
    TemplateError,
    collect_fields,
    parse_assignments,
    parse_form,
    render_body,
)

GH_TIMEOUT = 120
ISSUE_TEMPLATE_DIR = ".github/ISSUE_TEMPLATE"


class CreateError(Exception):
    """The issue could not be created."""


def _gh(args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["gh", *args],
        capture_output=True,
        text=True,
        timeout=GH_TIMEOUT,
    )
    if check and proc.returncode != 0:
        message = (proc.stderr or proc.stdout or "").strip()
        raise CreateError(message or f"gh {' '.join(args)} failed")
    return proc


def _repo(args: argparse.Namespace) -> str | None:
    return getattr(args, "repo", None)


def _list_templates(repo: str | None) -> list[dict[str, Any]]:
    """List the issue forms the repository offers."""
    try:
        proc = _gh(["api", "-X", "GET", f"repos/{repo}/contents/{ISSUE_TEMPLATE_DIR}"])
    except CreateError:
        return []
    try:
        entries = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return []
    return [e for e in entries if isinstance(e, dict) and e.get("type") == "file"]


def _cmd_list(args: argparse.Namespace) -> int:
    repo = _repo(args)
    if not repo:
        print("error: --repo OWNER/REPO is required", file=sys.stderr)
        return 2

    templates = _list_templates(repo)
    if not templates:
        print(f"No issue templates found in {repo} at {ISSUE_TEMPLATE_DIR}.")
        print("The repository may have none, or the token may not be able to read them.")
        return 0

    print(f"Issue templates in {repo}:")
    for entry in sorted(templates, key=lambda e: e.get("name", "")):
        name = entry.get("name", "")
        # config.yml is the chooser, not a form. A .yml template is a form.
        # A .md template is a legacy one.
        if name == "config.yml":
            kind = "config"
        elif name.endswith((".yml", ".yaml")):
            kind = "form"
        else:
            kind = "markdown"
        print(f"- {name} ({kind})")
    return 0


def _cmd_fields(args: argparse.Namespace) -> int:
    data, items = _read_form(args.form)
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


def _read_form(path: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    import issue_form

    data = issue_form._load_yaml(Path(path))
    items = parse_form(data)
    return data, items


@dataclass
class IssueDraft:
    """Everything needed to post one issue."""

    title: str
    body: str
    labels: list[str]
    issue_type: str | None
    assignees: list[str]


def _build_draft(args: argparse.Namespace) -> IssueDraft:
    """Work out the title, body, labels, type and assignees for the new issue."""
    if args.from_form:
        data, items = _read_form(args.from_form)
        values = parse_assignments(args.field) | parse_assignments(args.value)
        fields = collect_fields(items)

        missing = []
        for field in fields:
            key = field["id"] or field["label"]
            answer = values.get(key)
            if field["required"] and not answer:
                missing.append(key)
        if missing:
            raise CreateError(
                "required field(s) not filled: "
                + ", ".join(missing)
                + "\nNothing was posted. Fill them with --field <id>=<value>."
            )

        body = render_body(items, values)

        prefix = data.get("title")
        title = args.title or ""
        if prefix and not title.startswith(prefix):
            title = f"{prefix}{title}"
        if not title:
            raise CreateError("the form needs a title; pass --title")

        labels = _as_str_list(data.get("labels"))
        # A form may name an issue type. `gh issue create --type` sets it.
        issue_type = data.get("type") if isinstance(data.get("type"), str) else None
        # A form may name assignees. `gh issue create --assignee` sets them.
        assignees = _as_str_list(data.get("assignees"))
        return IssueDraft(title, body, labels, issue_type, assignees)

    if args.body_file:
        body = Path(args.body_file).read_text(encoding="utf-8")
    elif args.body is not None:
        body = args.body
    else:
        body = ""
    if not args.title:
        raise CreateError("--title is required")
    return IssueDraft(args.title, body, [], None, [])


def _as_str_list(value: Any) -> list[str]:
    """A top-level list may be written as a list, or as one string.

    kubernetes/kubernetes writes `labels: kind/bug` as a string. An
    unexpected type yields no entries rather than crashing.
    """
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(x) for x in value]
    return []

def _print_draft(draft: IssueDraft) -> None:
    """Print exactly what would be posted, and post nothing."""
    print(f"Title: {draft.title}")
    if draft.labels:
        print(f"Labels: {', '.join(draft.labels)}")
    if draft.issue_type:
        print(f"Type: {draft.issue_type}")
    if draft.assignees:
        print(f"Assignees: {', '.join(draft.assignees)}")
    print("Body:")
    print()
    print(draft.body)


def _cmd_create(args: argparse.Namespace) -> int:
    draft = _build_draft(args)

    if args.label:
        draft.labels = [str(x) for x in args.label]
    if args.type:
        draft.issue_type = args.type
    if args.assignee:
        draft.assignees = [str(x) for x in args.assignee]

    if args.dry_run:
        # Show exactly what would be posted, and post nothing. This is the
        # default: without --yes the command never posts, so --dry-run is
        # kept for explicitness and for callers that still pass it.
        _print_draft(draft)
        return 0

    if not args.yes:
        # Posting is public and cannot be undone, so it requires an
        # explicit opt in. Anything else prints the draft and stops.
        _print_draft(draft)
        return 0

    # The body is written to a file so that multi line Markdown, backticks
    # and shell characters are never re-interpreted by a shell.
    with tempfile.NamedTemporaryFile(
        "w", suffix=".md", delete=False, encoding="utf-8"
    ) as handle:
        handle.write(draft.body)
        body_path = handle.name
    try:
        cmd = ["issue", "create", "--title", draft.title, "--body-file", body_path]
        if args.repo:
            cmd += ["--repo", args.repo]
        for label in draft.labels:
            cmd += ["--label", label]
        if draft.issue_type:
            cmd += ["--type", draft.issue_type]
        for assignee in draft.assignees:
            cmd += ["--assignee", assignee]
        proc = _gh(cmd)
    finally:
        os.unlink(body_path)

    url = (proc.stdout or "").strip().splitlines()
    print(url[-1] if url else "")
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    cmd = ["issue", "view", str(args.number), "--json", "number,title,body,labels,url,state"]
    if args.repo:
        cmd += ["--repo", args.repo]
    proc = _gh(cmd)
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        print(proc.stdout)
        return 0
    print(f"#{data['number']} [{data['state']}] {data['title']}")
    print(f"URL: {data['url']}")
    labels = data.get("labels") or []
    if labels:
        names = [l.get("name", "") if isinstance(l, dict) else str(l) for l in labels]
        print(f"Labels: {', '.join(names)}")
    print()
    print(data.get("body", ""))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="issue-create", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list the repository's issue templates")
    p_list.add_argument("--repo", help="OWNER/REPO")
    p_list.set_defaults(func=_cmd_list)

    p_fields = sub.add_parser("fields", help="show what a form asks for")
    p_fields.add_argument("form")
    p_fields.add_argument("--json", action="store_true")
    p_fields.set_defaults(func=_cmd_fields)

    p_create = sub.add_parser("create", help="create an issue")
    p_create.add_argument("--title")
    p_create.add_argument("--body")
    p_create.add_argument("--body-file")
    p_create.add_argument("--from-form", help="a YAML issue form to fill")
    p_create.add_argument("--field", action="append", help="id=value (repeatable)")
    p_create.add_argument("--value", action="append", help="id=value (repeatable)")
    p_create.add_argument("--label", action="append", help="label to apply")
    p_create.add_argument("--type", help="issue type to set")
    p_create.add_argument("--assignee", action="append", help="assignee to apply")
    p_create.add_argument("--repo", help="OWNER/REPO")
    p_create.add_argument(
        "--dry-run",
        action="store_true",
        help="print what would be posted and post nothing (the default)",
    )
    p_create.add_argument(
        "--yes",
        action="store_true",
        help="actually post the issue (required; without it only the draft is printed)",
    )
    p_create.set_defaults(func=_cmd_create)

    p_show = sub.add_parser("show", help="show an issue")
    p_show.add_argument("number")
    p_show.add_argument("--repo", help="OWNER/REPO")
    p_show.set_defaults(func=_cmd_show)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except CreateError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4 if "required field" in str(exc) else 1
    except TemplateError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
