#!/usr/bin/env python3
"""Differential check: does issue-form render like GitHub renders?

Every case pairs a real issue form from a real repository with the body of a
real issue that was submitted through that form. The oracle is GitHub's own
rendering, captured from the issue body.

Usage: python3 tests/test_against_real_issues.py

The issue bodies are committed as fixtures under tests/fixtures/ so the test
needs no network.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "issue_form.py"

spec = importlib.util.spec_from_loader(
    "issue_form", importlib.machinery.SourceFileLoader("issue_form", str(SCRIPT))
)
issue_form = importlib.util.module_from_spec(spec)
sys.modules["issue_form"] = issue_form
spec.loader.exec_module(issue_form)

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class RealIssueRenderingTest(unittest.TestCase):
    """Each fixture is (form yaml, real GitHub-rendered body, field values)."""

    def _check(self, fixture_name: str) -> None:
        fixture = load_fixture(fixture_name)
        form_text = fixture["form"]
        expected = fixture["body"]
        values = fixture["values"]

        # The form is parsed with PyYAML directly, since the fixture stores it
        # as text rather than as a file.
        import yaml

        data = yaml.safe_load(form_text)
        items = issue_form.parse_form(data)
        actual = issue_form.render_body(items, values)
        self.assertEqual(
            actual.rstrip("\n"),
            expected.rstrip("\n"),
            f"{fixture_name}: rendered body differs from GitHub's",
        )

    def test_home_assistant_bug_report(self):
        self._check("home_assistant_bug_report.json")

    def test_vite_bug_report(self):
        self._check("vite_bug_report.json")

    def test_go_language_change(self):
        self._check("go_language_change.json")

    def test_nodejs_bug_report(self):
        self._check("nodejs_bug_report.json")


class NoResponseTest(unittest.TestCase):
    def test_empty_field_renders_no_response(self):
        items = issue_form.parse_form(
            {
                "name": "T",
                "description": "D",
                "body": [
                    {"type": "input", "id": "a", "attributes": {"label": "A"}},
                    {"type": "input", "id": "b", "attributes": {"label": "B"}},
                ],
            }
        )
        body = issue_form.render_body(items, {"a": "filled"})
        self.assertIn("### A\n\nfilled", body)
        self.assertIn("### B\n\n_No response_", body)

    def test_unticked_checkbox_group_renders_all_boxes_empty(self):
        items = issue_form.parse_form(
            {
                "name": "T",
                "description": "D",
                "body": [
                    {
                        "type": "checkboxes",
                        "id": "c",
                        "attributes": {
                            "label": "C",
                            "options": [{"label": "one"}, {"label": "two"}],
                        },
                    }
                ],
            }
        )
        body = issue_form.render_body(items, {})
        self.assertIn("- [ ] one", body)
        self.assertIn("- [ ] two", body)

    def test_ticked_checkbox_ticks_only_the_chosen_option(self):
        items = issue_form.parse_form(
            {
                "name": "T",
                "description": "D",
                "body": [
                    {
                        "type": "checkboxes",
                        "id": "c",
                        "attributes": {
                            "label": "C",
                            "options": [{"label": "one"}, {"label": "two"}],
                        },
                    }
                ],
            }
        )
        body = issue_form.render_body(items, {"c": ["two"]})
        self.assertIn("- [ ] one", body)
        self.assertIn("- [x] two", body)


class DropdownTest(unittest.TestCase):
    def test_dropdown_value_must_be_an_option(self):
        items = issue_form.parse_form(
            {
                "name": "T",
                "description": "D",
                "body": [
                    {
                        "type": "dropdown",
                        "id": "d",
                        "attributes": {"label": "D", "options": ["npm", "pnpm"]},
                    }
                ],
            }
        )
        with self.assertRaises(issue_form.TemplateError):
            issue_form.render_body(items, {"d": "yarn"})

    def test_dropdown_value_renders_verbatim(self):
        items = issue_form.parse_form(
            {
                "name": "T",
                "description": "D",
                "body": [
                    {
                        "type": "dropdown",
                        "id": "d",
                        "attributes": {"label": "D", "options": ["npm", "pnpm"]},
                    }
                ],
            }
        )
        self.assertIn("### D\n\npnpm", issue_form.render_body(items, {"d": "pnpm"}))


class ValidationTest(unittest.TestCase):
    def _form(self, **overrides):
        form = {"name": "T", "description": "D", "body": []}
        form.update(overrides)
        return form

    def test_missing_name_is_rejected(self):
        form = self._form(body=[{"type": "input", "attributes": {"label": "A"}}])
        del form["name"]
        with self.assertRaises(issue_form.TemplateError):
            issue_form.parse_form(form)

    def test_missing_description_is_rejected(self):
        form = self._form(body=[{"type": "input", "attributes": {"label": "A"}}])
        del form["description"]
        with self.assertRaises(issue_form.TemplateError):
            issue_form.parse_form(form)

    def test_duplicate_ids_are_rejected(self):
        with self.assertRaises(issue_form.TemplateError):
            issue_form.parse_form(
                self._form(
                    body=[
                        {"type": "input", "id": "x", "attributes": {"label": "A"}},
                        {"type": "input", "id": "x", "attributes": {"label": "B"}},
                    ]
                )
            )

    def test_duplicate_labels_are_rejected(self):
        with self.assertRaises(issue_form.TemplateError):
            issue_form.parse_form(
                self._form(
                    body=[
                        {"type": "input", "id": "x", "attributes": {"label": "A"}},
                        {"type": "input", "id": "y", "attributes": {"label": "A"}},
                    ]
                )
            )

    def test_markdown_only_body_is_rejected(self):
        with self.assertRaises(issue_form.TemplateError):
            issue_form.parse_form(
                self._form(body=[{"type": "markdown", "attributes": {"value": "hi"}}])
            )

    def test_invalid_type_is_rejected(self):
        with self.assertRaises(issue_form.TemplateError):
            issue_form.parse_form(
                self._form(body=[{"type": "bogus", "attributes": {"label": "A"}}])
            )

    def test_bad_id_characters_are_rejected(self):
        with self.assertRaises(issue_form.TemplateError):
            issue_form.parse_form(
                self._form(body=[{"type": "input", "id": "bad id!", "attributes": {"label": "A"}}])
            )

    def test_dropdown_without_options_is_rejected(self):
        with self.assertRaises(issue_form.TemplateError):
            issue_form.parse_form(
                self._form(body=[{"type": "dropdown", "attributes": {"label": "D"}}])
            )

    def test_unknown_top_level_key_is_rejected(self):
        with self.assertRaises(issue_form.TemplateError):
            issue_form.parse_form(
                self._form(body=[{"type": "input", "attributes": {"label": "A"}}], bogus=1)
            )


if __name__ == "__main__":
    unittest.main()
