#!/usr/bin/env python3
"""Build the differential fixtures from real issue bodies.

Each fixture pairs a real GitHub issue form (from a real repository) with the
body of a real issue that was submitted through that form, plus the field
answers that reproduce that body.

Usage: python3 tests/build_fixtures.py <source-dir>

The source dir holds, per case:
  <case>_form.yml   the form, fetched from the repository
  <case>_body.txt   the issue body, fetched from the issue

The values are derived from the real body, so the test is a true
differential: render(values) must equal body, byte for byte.

This script is a one-off tool for refreshing the fixtures. The committed
fixtures are what the test reads.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))

NO_RESPONSE = "_No response_"

SECTION_RE = re.compile(r"^### (.+)$", re.MULTILINE)


def split_sections(body: str) -> list[tuple[str, str]]:
    """Split a rendered body into (label, content) pairs."""
    matches = list(SECTION_RE.finditer(body))
    sections = []
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        sections.append((match.group(1).strip(), body[start:end].strip("\n")))
    return sections


def value_from_content(content: str, ftype: str, fenced: bool) -> object:
    """Recover the answer GitHub was given from the rendered content.

    `fenced` says whether the form asked for a code block (a `render:` hint).
    Only then does a fence in the content come from the form. A fence the
    reporter typed themselves is part of their answer and must be kept.
    """
    content = content.strip("\n")
    if content == NO_RESPONSE:
        return "" if ftype != "checkboxes" else []
    if ftype == "checkboxes":
        chosen = []
        for line in content.splitlines():
            match = re.match(r"^- \[([ xX])\] (.*)$", line)
            if match and match.group(1).lower() == "x":
                chosen.append(match.group(2))
        return chosen
    if fenced:
        fence = re.match(r"^```(\w*)\n(.*)\n```$", content, re.DOTALL)
        if fence:
            return fence.group(2)
    return content


def build_case(name: str, form_text: str, body_text: str) -> dict:
    import yaml

    data = yaml.safe_load(form_text)
    items = data.get("body") or []
    by_label = {str(i.get("attributes", {}).get("label")): i for i in items if i.get("type") != "markdown"}

    values: dict[str, object] = {}
    for label, content in split_sections(body_text):
        item = by_label.get(label)
        if item is None:
            raise SystemExit(f"{name}: body has a section with no matching field: {label!r}")
        key = item.get("id") or label
        render_hint = (item.get("attributes") or {}).get("render")
        values[key] = value_from_content(content, item.get("type"), bool(render_hint))

    return {"form": form_text, "body": body_text, "values": values}


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    source = pathlib.Path(sys.argv[1])
    here = pathlib.Path(__file__).resolve().parent / "fixtures"
    here.mkdir(parents=True, exist_ok=True)

    for form_path in sorted(source.glob("*_form.yml")):
        name = form_path.name[: -len("_form.yml")]
        body_path = source / f"{name}_body.txt"
        if not body_path.exists():
            print(f"skip {name}: no body file")
            continue
        case = build_case(name, form_path.read_text(encoding="utf-8"), body_path.read_text(encoding="utf-8"))
        (here / f"{name}.json").write_text(json.dumps(case, indent=1), encoding="utf-8")
        print(f"wrote {name}.json ({len(case['values'])} fields)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
