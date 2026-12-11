#!/usr/bin/env python3
"""issue-form: read a GitHub issue form (YAML) and render an issue body.

  issue-form fields  <template.yml> [--json]
  issue-form render  <template.yml> [--field id=value ...] [--value id=value ...]
  issue-form check   <template.yml> [--field id=value ...] [--value id=value ...]

`fields` lists the fields a template asks for, in template order.
`render` produces the issue body GitHub would produce from that template.
`check` reports which required fields are still empty.

WHY THIS EXISTS
`gh issue create` cannot fill a YAML issue form. It has no --field flag, and
its --template flag only handles legacy Markdown templates. So an agent that
must respect a repo's form has to render the body itself and post it with
--body-file. The rendering must match GitHub's own, or the issue will not
look like one that came through the form.

This is the shared core: issue-create uses it to render, issue-templates
uses it to validate and to describe a form.

EXIT CODES
  0  success
  1  the operation failed (message on stderr)
  2  bad arguments
  3  the template is invalid (message on stderr)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

# GitHub renders an unanswered field as this literal string.
NO_RESPONSE = "_No response_"

# A textarea with a `render:` hint is fenced in the body. GitHub picks the
# fence language from the render value: "text" -> text, "yaml" -> yaml,
# "shell" -> shell, "txt" -> txt, "js" -> js.
RENDER_FENCES = {
    "text": "text",
    "txt": "txt",
    "yaml": "yaml",
    "yml": "yaml",
    "shell": "shell",
    "sh": "shell",
    "bash": "shell",
    "js": "js",
    "javascript": "js",
    "json": "json",
    "html": "html",
    "css": "css",
    "diff": "diff",
    "python": "python",
    "ruby": "ruby",
    "rust": "rust",
    "go": "go",
}

# The field types GitHub's issue form schema allows.
VALID_TYPES = {"markdown", "input", "textarea", "dropdown", "checkboxes", "upload"}

# The top level keys an issue form may carry.
VALID_TOP_KEYS = {"name", "description", "title", "labels", "assignees", "body", "type", "projects"}


class TemplateError(Exception):
    """The template is not a valid GitHub issue form."""


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml  # PyYAML
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise TemplateError(
            "PyYAML is required to read issue forms. Install it with "
            "`python3 -m pip install pyyaml`, or use `uv run --with pyyaml`."
        ) from exc
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise TemplateError(f"cannot read {path}: {exc}") from exc
    except Exception as exc:  # yaml.YAMLError and friends
        raise TemplateError(f"cannot parse {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise TemplateError(f"{path}: a form must be a YAML mapping, not {type(data).__name__}")
    return data


def _require_string(value: Any, where: str) -> str:
    if not isinstance(value, str):
        raise TemplateError(f"{where} must be a string, not {type(value).__name__}")
    if not value.strip():
        raise TemplateError(f"{where} must not be empty or only whitespace")
    return value


# YAML parses these unquoted strings as booleans, so GitHub forbids them as
# keys. See "Forbidden keys" in GitHub's validation-error list.
FORBIDDEN_KEYS = {
    "y", "Y", "yes", "Yes", "YES",
    "n", "N", "no", "No", "NO",
    "true", "True", "TRUE", "false", "False", "FALSE",
    "on", "On", "ON", "off", "Off", "OFF",
}

# GitHub refuses these words in the label of an input or textarea, because
# a label is published and attackers use it to fish for credentials.
FORBIDDEN_LABEL_WORDS = ("password", "passwd", "pwd")

# Rails' parameterize, which GitHub uses to turn a label into a field
# reference when the field has no id. This is a close enough copy to spot
# the collisions GitHub rejects.
def _parameterize(value: str) -> str:
    out: list[str] = []
    for ch in value.lower():
        if ch.isalnum():
            out.append(ch)
        elif ch in "-_" and out and out[-1] != "-":
            out.append("-")
    return "".join(out).strip("-")


def _validate_id(value: str, where: str) -> str:
    # GitHub: "id can only contain numbers, letters, -, _"
    if not value or not all(c.isalnum() or c in "-_" for c in value):
        raise TemplateError(f"{where}: id may only contain letters, numbers, '-' and '_'")
    return value


def parse_form(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate a form and return its body items in order.

    Validation mirrors GitHub's own "Common validation errors when creating
    issue forms" list, restricted to the checks that a script can make
    without a network call.
    """
    # A YAML key like `yes` parses as the boolean True, so the key is not a
    # string at all. GitHub forbids these outright. This is checked before
    # the unknown-key check, because a forbidden key is also an unknown key
    # and the forbidden message is the one that explains the fix.
    forbidden = {k for k in data if str(k) in FORBIDDEN_KEYS}
    if forbidden:
        raise TemplateError(
            f"forbidden top level key(s): {', '.join(sorted(str(k) for k in forbidden))}; "
            "these parse as booleans in YAML, so quote them or rename them"
        )

    unknown = set(data) - VALID_TOP_KEYS
    if unknown:
        raise TemplateError(
            f"unknown top level key(s): {', '.join(sorted(str(k) for k in unknown))}"
        )

    name = data.get("name")
    if name is None:
        raise TemplateError("required top level key 'name' is missing")
    _require_string(name, "name")

    description = data.get("description")
    if description is None:
        raise TemplateError("required top level key 'description' is missing")
    _require_string(description, "description")

    body = data.get("body")
    if not isinstance(body, list) or not body:
        raise TemplateError("required top level key 'body' is missing or not a list")

    seen_ids: set[str] = set()
    seen_labels: set[str] = set()
    seen_refs: dict[str, str] = {}
    items: list[dict[str, Any]] = []

    for index, item in enumerate(body):
        where = f"body[{index}]"
        if not isinstance(item, dict):
            raise TemplateError(f"{where}: must be a mapping")
        ftype = item.get("type")
        if ftype is None:
            raise TemplateError(f"{where}: required key 'type' is missing")
        if ftype not in VALID_TYPES:
            raise TemplateError(f"{where}: {ftype!r} is not a valid input type")

        attributes = item.get("attributes")
        if not isinstance(attributes, dict):
            raise TemplateError(f"{where}: required attribute key 'value'/'label' is missing")

        item_id = item.get("id")
        if item_id is not None:
            item_id = _validate_id(_require_string(item_id, f"{where}: id"), f"{where}: id")
            if item_id in seen_ids:
                raise TemplateError(f"{where}: duplicate id {item_id!r}")
            seen_ids.add(item_id)

        label = attributes.get("label")
        if ftype != "markdown":
            if label is None:
                raise TemplateError(f"{where}: required attribute key 'label' is missing")
            label = _require_string(label, f"{where}: label")
            if label in seen_labels:
                raise TemplateError(f"{where}: duplicate label {label!r}")
            seen_labels.add(label)

            if ftype in {"input", "textarea"}:
                lowered = label.lower()
                for word in FORBIDDEN_LABEL_WORDS:
                    if word in lowered:
                        raise TemplateError(
                            f"{where}: label contains the forbidden word {word!r}; "
                            "a published label must not invite credentials"
                        )

            # A field without an id gets its reference from its label. Two
            # labels that parameterize the same way collide.
            ref = item_id if item_id is not None else _parameterize(label)
            if ref and ref in seen_refs:
                raise TemplateError(
                    f"{where}: label is too similar to {seen_refs[ref]!r}; "
                    f"both become the reference {ref!r}. Give one a unique id."
                )
            if ref:
                seen_refs[ref] = label

        options = attributes.get("options")
        if ftype in {"dropdown", "checkboxes"}:
            if not isinstance(options, list) or not options:
                raise TemplateError(f"{where}: 'options' is required for {ftype}")
            seen_options: list[str] = set()
            for opt in options:
                if ftype == "checkboxes":
                    if not isinstance(opt, dict) or "label" not in opt:
                        raise TemplateError(f"{where}: checkbox options need a 'label'")
                    opt_label = _require_string(opt["label"], f"{where}: option label")
                    if opt_label.lower() == "none":
                        raise TemplateError(f"{where}: options must not include the reserved word 'none'")
                    if opt_label in seen_options:
                        raise TemplateError(f"{where}: checkbox options must have unique labels")
                    seen_options.add(opt_label)
                else:
                    if isinstance(opt, bool):
                        raise TemplateError(f"{where}: options must not include booleans")
                    opt_label = _require_string(opt, f"{where}: option")
                    if opt_label.lower() == "none":
                        raise TemplateError(f"{where}: options must not include the reserved word 'none'")
                    if opt_label in seen_options:
                        raise TemplateError(f"{where}: options must be unique")
                    seen_options.add(opt_label)

        items.append(item)

    if not any(item.get("type") != "markdown" for item in items):
        raise TemplateError("body must contain at least one non-markdown field")

    return items


def _field_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item for item in items if item.get("type") != "markdown"]


def _option_labels(item: dict[str, Any]) -> list[str]:
    options = (item.get("attributes") or {}).get("options") or []
    if item.get("type") == "checkboxes":
        return [opt["label"] for opt in options]
    return [str(opt) for opt in options]


def _as_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "y", "on", "x"}


def _render_dropdown(item: dict[str, Any], value: str) -> str:
    options = _option_labels(item)
    if value not in options:
        raise TemplateError(
            f"dropdown {item.get('id') or (item.get('attributes') or {}).get('label')!r}: "
            f"{value!r} is not one of the options {options}"
        )
    return value


def _render_checkboxes(item: dict[str, Any], chosen: list[str]) -> str:
    """Render a checkbox group as a Markdown task list.

    GitHub renders the group under its label as a task list, with a box
    ticked for each option the reporter selected.

    The selected options are matched against the option labels exactly.
    Labels routinely contain commas, so the value is carried as a list of
    whole labels rather than as one comma separated string.
    """
    options = _option_labels(item)
    selected = set(chosen)
    unknown = selected - set(options)
    if unknown:
        raise TemplateError(
            f"checkbox {item.get('id') or (item.get('attributes') or {}).get('label')!r}: "
            f"unknown option(s) {sorted(unknown)}; options are {options}"
        )
    return "\n".join(f"- [{'x' if opt in selected else ' '}] {opt}" for opt in options)


def render_body(
    items: list[dict[str, Any]],
    values: dict[str, Any],
) -> str:
    """Render the issue body the way GitHub renders a form submission.

    `values` maps a field id (or, for a field with no id, its label) to the
    answer. A checkbox field maps to a list of the selected option labels;
    every other field maps to a string.

    The rules, each confirmed against a real issue body submitted through
    the matching form:

    - A `markdown` item is NOT part of the rendered body. It is guidance
      shown next to the form, not an answer.
    - A field with no answer renders as `_No response_`.
    - A textarea with a `render:` hint is fenced in that language, and an
      empty one still gets an empty fence (```yaml\\n\\n```).
    - A textarea with no `render:` hint keeps the answer exactly as it was
      given, including any fence the reporter typed themselves.
    - A checkbox group renders as a Markdown task list, ticked for the
      options that were selected.
    - A dropdown renders the chosen option verbatim.
    """
    blocks: list[str] = []
    for item in items:
        ftype = item.get("type")
        attributes = item.get("attributes") or {}
        if ftype == "markdown":
            continue

        label = attributes.get("label")
        key = item.get("id") or label
        raw = values.get(key)
        if ftype == "checkboxes":
            selected = [str(x) for x in raw] if isinstance(raw, (list, tuple)) else []
            blocks.append(f"### {label}\n\n{_render_checkboxes(item, selected)}")
            continue

        answer = raw if isinstance(raw, str) else ""
        # Only newlines are trimmed. Leading spaces and tabs survive, because
        # GitHub keeps them (a pasted log line can start with a tab).
        answer = answer.strip("\n")

        if ftype == "dropdown":
            body = _render_dropdown(item, answer.strip()) if answer.strip() else NO_RESPONSE
        elif ftype == "textarea":
            fence = RENDER_FENCES.get(str(attributes.get("render", "")).strip().lower())
            if fence:
                body = f"```{fence}\n{answer}\n```" if answer.strip() else f"```{fence}\n\n```"
            else:
                body = answer if answer.strip() else NO_RESPONSE
        else:
            body = answer if answer.strip() else NO_RESPONSE

        blocks.append(f"### {label}\n\n{body}")

    return "\n\n".join(blocks).rstrip() + "\n"


def collect_fields(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Describe the fields a template asks for, in template order."""
    fields = []
    for item in _field_items(items):
        attributes = item.get("attributes") or {}
        validations = item.get("validations") or {}
        entry: dict[str, Any] = {
            "id": item.get("id"),
            "label": attributes.get("label"),
            "type": item.get("type"),
            "required": bool(validations.get("required")),
        }
        description = attributes.get("description")
        if description:
            entry["description"] = str(description).rstrip("\n")
        placeholder = attributes.get("placeholder")
        if placeholder:
            entry["placeholder"] = str(placeholder).rstrip("\n")
        options = _option_labels(item)
        if options:
            entry["options"] = options
        if attributes.get("render"):
            entry["render"] = attributes["render"]
        fields.append(entry)
    return fields


def parse_assignments(pairs: list[str] | None) -> dict[str, Any]:
    """Parse `key=value` arguments into a dict.

    A `--field` is a field answer. A `--value` is the same thing; it exists
    so a caller can be explicit about which flag carries data.

    Repeating a key accumulates its values into a list. That is how a
    checkbox group is given: one `--field id="<option label>"` per ticked
    option, because option labels contain commas and cannot be split on one.
    """
    result: dict[str, Any] = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise TemplateError(f"expected key=value, got {pair!r}")
        key, _, value = pair.partition("=")
        key = key.strip()
        if not key:
            raise TemplateError(f"expected a key before '=' in {pair!r}")
        if key in result:
            existing = result[key]
            if isinstance(existing, list):
                existing.append(value)
            else:
                result[key] = [existing, value]
        else:
            result[key] = value
    return result


def _load_and_parse(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    data = _load_yaml(path)
    items = parse_form(data)
    return data, items


def _cmd_fields(args: argparse.Namespace) -> int:
    data, items = _load_and_parse(Path(args.template))
    fields = collect_fields(items)
    if args.json:
        print(json.dumps({"template": args.template, "fields": fields}, indent=2))
        return 0
    print(f"Template: {data.get('name')}")
    description = data.get("description")
    if description:
        print(f"Description: {description}")
    title_prefix = data.get("title")
    if title_prefix:
        print(f"Title prefix: {title_prefix}")
    labels = data.get("labels")
    if labels:
        print(f"Labels: {', '.join(str(x) for x in labels)}")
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


def _cmd_render(args: argparse.Namespace) -> int:
    _, items = _load_and_parse(Path(args.template))
    values = parse_assignments(args.field) | parse_assignments(args.value)
    body = render_body(items, values)
    if args.out:
        Path(args.out).write_text(body, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(body)
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    _, items = _load_and_parse(Path(args.template))
    values = parse_assignments(args.field) | parse_assignments(args.value)
    fields = collect_fields(items)
    missing = []
    for field in fields:
        key = field["id"] or field["label"]
        answer = (values.get(key) or "").strip()
        if field["required"] and not answer:
            missing.append(key)
    if missing:
        print("Missing required field(s): " + ", ".join(missing), file=sys.stderr)
        return 1
    print("All required fields are filled.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="issue-form", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_fields = sub.add_parser("fields", help="list the fields a template asks for")
    p_fields.add_argument("template")
    p_fields.add_argument("--json", action="store_true")
    p_fields.set_defaults(func=_cmd_fields)

    p_render = sub.add_parser("render", help="render an issue body from a template")
    p_render.add_argument("template")
    p_render.add_argument("--field", action="append", help="id=value (repeatable)")
    p_render.add_argument("--value", action="append", help="id=value (repeatable)")
    p_render.add_argument("--out", help="write the body to this file instead of stdout")
    p_render.set_defaults(func=_cmd_render)

    p_check = sub.add_parser("check", help="report unfilled required fields")
    p_check.add_argument("template")
    p_check.add_argument("--field", action="append", help="id=value (repeatable)")
    p_check.add_argument("--value", action="append", help="id=value (repeatable)")
    p_check.set_defaults(func=_cmd_check)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except TemplateError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
