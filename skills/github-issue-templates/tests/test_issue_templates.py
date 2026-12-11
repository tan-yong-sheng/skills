"""The linter and the scaffolder must agree with GitHub's rules.

The rules here come from GitHub's own "common validation errors when
creating issue forms" page, not from what looks sensible. A few of them
surprise people, so each one has a test that says why it exists.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "issue_templates.py"


def run_lint(directory: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "lint", str(directory)],
        capture_output=True,
        text=True,
    )


def write(directory: Path, name: str, content: str) -> None:
    (directory / name).write_text(textwrap.dedent(content).lstrip(), encoding="utf-8")


class LintTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_a_valid_bug_form_passes(self) -> None:
        write(
            self.dir,
            "bug_report.yml",
            """\
            name: Bug report
            description: Report a bug
            body:
              - type: textarea
                id: problem
                attributes:
                  label: Describe the bug
                validations:
                  required: true
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok   bug_report.yml", result.stdout)

    def test_a_form_without_a_described_field_fails(self) -> None:
        # A form made only of markdown has nothing to submit.
        write(
            self.dir,
            "empty.yml",
            """\
            name: Empty
            description: A form with nothing to fill in
            body:
              - type: markdown
                attributes:
                  value: hello
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("at least one non-markdown field", result.stdout)

    def test_a_missing_name_fails(self) -> None:
        write(
            self.dir,
            "noname.yml",
            """\
            description: No name here
            body:
              - type: input
                id: a
                attributes:
                  label: A
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("'name' is missing", result.stdout)

    def test_a_duplicate_id_fails(self) -> None:
        write(
            self.dir,
            "dup.yml",
            """\
            name: Dup
            description: Two fields with the same id
            body:
              - type: input
                id: same
                attributes:
                  label: A
              - type: input
                id: same
                attributes:
                  label: B
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("duplicate id 'same'", result.stdout)

    def test_a_duplicate_label_fails(self) -> None:
        write(
            self.dir,
            "duplabel.yml",
            """\
            name: Dup
            description: Two fields with the same label
            body:
              - type: input
                id: a
                attributes:
                  label: Details
              - type: input
                id: b
                attributes:
                  label: Details
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("duplicate label 'Details'", result.stdout)

    def test_an_id_with_a_space_fails(self) -> None:
        write(
            self.dir,
            "badid.yml",
            """\
            name: Bad id
            description: An id that is not allowed
            body:
              - type: input
                id: not allowed!
                attributes:
                  label: A
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("id may only contain", result.stdout)

    def test_a_dropdown_with_the_reserved_option_none_fails(self) -> None:
        write(
            self.dir,
            "none.yml",
            """\
            name: None
            description: A dropdown with a reserved option
            body:
              - type: dropdown
                id: choice
                attributes:
                  label: Pick one
                  options:
                    - none
                    - something
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("reserved word 'none'", result.stdout)

    def test_a_dropdown_with_boolean_options_fails(self) -> None:
        write(
            self.dir,
            "bool.yml",
            """\
            name: Bool
            description: A dropdown with booleans
            body:
              - type: dropdown
                id: choice
                attributes:
                  label: Pick one
                  options:
                    - true
                    - false
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("must not include booleans", result.stdout)

    def test_a_checkbox_option_may_be_required(self) -> None:
        # GitHub's schema allows required: true on a checkbox option. A
        # linter that rejects it flags a working form as broken.
        write(
            self.dir,
            "checkbox.yml",
            """\
            name: Checkbox
            description: A checkbox option that is required
            body:
              - type: checkboxes
                id: accept
                attributes:
                  label: Confirm
                  options:
                    - label: I agree
                      required: true
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_forbidden_boolean_key_fails(self) -> None:
        # `yes` parses as the boolean True in YAML. GitHub forbids these
        # keys outright rather than treating them as a string.
        write(
            self.dir,
            "forbidden.yml",
            """\
            name: Forbidden
            description: A form with a forbidden key
            yes: something
            body:
              - type: input
                id: a
                attributes:
                  label: A
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("forbidden top level key", result.stdout)

    def test_a_label_containing_a_forbidden_word_fails(self) -> None:
        # A label is published with the issue. GitHub refuses words that
        # invite people to post credentials.
        write(
            self.dir,
            "password.yml",
            """\
            name: Password
            description: A form that asks for a password
            body:
              - type: input
                id: secret
                attributes:
                  label: Password
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("forbidden word 'password'", result.stdout)

    def test_two_labels_that_parameterize_the_same_way_fail(self) -> None:
        # GitHub turns a label into a field reference. Two labels that
        # parameterize the same collide, so the form is rejected.
        write(
            self.dir,
            "similar.yml",
            """\
            name: Similar
            description: Two labels that collide
            body:
              - type: input
                attributes:
                  label: Name?
              - type: input
                id: name
                attributes:
                  label: Name???????
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("too similar", result.stdout)

    def test_an_empty_name_fails(self) -> None:
        write(
            self.dir,
            "empty_name.yml",
            """\
            name: ""
            description: "File a bug report"
            body:
              - type: input
                id: a
                attributes:
                  label: A
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("must not be empty", result.stdout)

    def test_labels_may_be_a_single_string(self) -> None:
        # kubernetes/kubernetes uses `labels: kind/bug` and its form works.
        write(
            self.dir,
            "onelabel.yml",
            """\
            name: One label
            description: A form with a single label as a string
            labels: kind/bug
            body:
              - type: input
                id: a
                attributes:
                  label: A
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_config_yml_is_not_linted_as_a_form(self) -> None:
        # config.yml has no body. Treating it as a broken form reports a
        # false positive on every repository that uses one.
        write(
            self.dir,
            "config.yml",
            """\
            blank_issues_enabled: true
            contact_links:
              - name: Known issues
                url: https://github.com/OWNER/REPO/issues
                about: Search first
            """,
        )
        write(
            self.dir,
            "bug_report.yml",
            """\
            name: Bug
            description: A form
            body:
              - type: input
                id: a
                attributes:
                  label: A
            """,
        )
        # config.yml with the placeholder still fails; fix it and re-check
        text = (self.dir / "config.yml").read_text(encoding="utf-8")
        (self.dir / "config.yml").write_text(
            text.replace("OWNER/REPO", "tan-yong-sheng/tan-yong-sheng"), encoding="utf-8"
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok   config.yml", result.stdout)
        self.assertIn("ok   bug_report.yml", result.stdout)

    def test_a_config_url_with_the_owner_repo_placeholder_fails(self) -> None:
        write(
            self.dir,
            "config.yml",
            """\
            contact_links:
              - name: Known issues
                url: https://github.com/OWNER/REPO/issues
                about: Search first
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("OWNER/REPO placeholder", result.stdout)

    def test_a_config_with_an_unknown_key_fails(self) -> None:
        write(
            self.dir,
            "config.yml",
            """\
            blank_issues_enabled: true
            something_else: true
            """,
        )
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("unknown key", result.stdout)

    def test_an_invalid_yaml_file_fails_with_a_clear_message(self) -> None:
        write(self.dir, "broken.yml", "body: [unclosed")
        result = run_lint(self.dir)
        self.assertEqual(result.returncode, 3)
        self.assertIn("cannot parse", result.stdout)


class ScaffoldTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_scaffolding_a_bug_form_produces_a_valid_form(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "scaffold", "bug", "--out", str(self.dir)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.dir / "bug_report.yml").exists())

        lint = run_lint(self.dir)
        self.assertEqual(lint.returncode, 0, lint.stdout + lint.stderr)

    def test_scaffolding_does_not_overwrite_without_force(self) -> None:
        first = subprocess.run(
            [sys.executable, str(SCRIPT), "scaffold", "bug", "--out", str(self.dir)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(first.returncode, 0)
        second = subprocess.run(
            [sys.executable, str(SCRIPT), "scaffold", "bug", "--out", str(self.dir)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(second.returncode, 1)
        self.assertIn("already exists", second.stderr)

    def test_scaffolding_config_writes_the_two_supported_keys(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "scaffold-config", "--out", str(self.dir)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        target = self.dir / "config.yml"
        self.assertTrue(target.exists())

        lint = run_lint(self.dir)
        self.assertEqual(lint.returncode, 3)  # OWNER/REPO is still a placeholder
        self.assertIn("OWNER/REPO placeholder", lint.stdout)


if __name__ == "__main__":
    unittest.main()
