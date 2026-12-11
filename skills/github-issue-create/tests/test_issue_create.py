"""The issue-create script must never post half an issue.

Most tests run with --dry-run, or with no --yes, so nothing reaches
GitHub. The posting tests put a fake `gh` on PATH and pass --yes, which
exercises the real gh invocation without touching the network. They check
the two things that matter most: the rendered body matches the form, and a
missing required field stops the post.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "issue_create.py"


def run(*args: str, env: dict | None = None) -> subprocess.CompletedProcess[str]:
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        env=full_env,
    )


FORM = textwrap.dedent(
    """\
    name: Bug report
    description: Report a bug
    title: "[Bug] "
    labels: ["bug"]
    body:
      - type: markdown
        attributes:
          value: Describe the problem.
      - type: textarea
        id: problem
        attributes:
          label: Describe the bug
          render: text
        validations:
          required: true
      - type: input
        id: version
        attributes:
          label: Version
        validations:
          required: true
      - type: dropdown
        id: area
        attributes:
          label: Area
          options:
            - cli
            - tui
            - api
      - type: checkboxes
        id: tried
        attributes:
          label: What did you try?
          options:
            - label: Restarted
            - label: Upgraded
            - label: Read the docs
    """
)


class LibraryLocationTests(unittest.TestCase):
    """The script must find issue_form.py wherever the sibling skill sits.

    The sibling has shipped under two directory names. A deployment that
    only has one of them must still work, and a deployment with neither
    must fail loudly instead of posting something unrendered.
    """

    def _copy_skill(self, sibling_names: list[str]) -> Path:
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        skill = root / "github-issue-create"
        (skill / "scripts").mkdir(parents=True)
        shutil.copy(SCRIPT, skill / "scripts" / "issue_create.py")
        source = SCRIPT.parent.parent.parent / "github-issue-templates" / "scripts"
        for name in sibling_names:
            target = root / name / "scripts"
            target.mkdir(parents=True)
            for module in ("issue_form.py", "issue_templates.py"):
                shutil.copy(source / module, target / module)
        return skill

    def _run(self, skill: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(skill / "scripts" / "issue_create.py"), *args],
            capture_output=True,
            text=True,
        )

    def test_it_works_with_the_github_prefixed_sibling_name(self) -> None:
        skill = self._copy_skill(["github-issue-templates"])
        result = self._run(skill, "--help")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_it_works_with_the_bare_sibling_name(self) -> None:
        skill = self._copy_skill(["issue-templates"])
        result = self._run(skill, "--help")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_it_fails_loudly_when_the_sibling_is_missing(self) -> None:
        skill = self._copy_skill([])
        result = self._run(skill, "--help")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("issue_form.py", result.stdout + result.stderr)


class CreateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.form = self.dir / "bug_report.yml"
        self.form.write_text(FORM, encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_dry_run_renders_the_body_and_posts_nothing(self) -> None:
        result = run(
            "create",
            "--from-form", str(self.form),
            "--field", "problem=It crashes on start",
            "--field", "version=1.2.3",
            "--field", "area=tui",
            "--field", "tried=Restarted",
            "--field", "tried=Read the docs",
            "--dry-run",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        # The title prefix from the form is applied.
        self.assertIn("Title: [Bug] ", result.stdout)
        # The labels from the form are applied.
        self.assertIn("Labels: bug", result.stdout)
        # The body renders each field as a heading with its answer.
        self.assertIn("### Describe the bug", result.stdout)
        self.assertIn("It crashes on start", result.stdout)
        self.assertIn("### Version", result.stdout)
        self.assertIn("1.2.3", result.stdout)
        # A dropdown renders the chosen option verbatim.
        self.assertIn("### Area", result.stdout)
        self.assertIn("tui", result.stdout)
        # Checkboxes render as a task list, with the chosen ones ticked.
        self.assertIn("- [x] Restarted", result.stdout)
        self.assertIn("- [ ] Upgraded", result.stdout)
        self.assertIn("- [x] Read the docs", result.stdout)
        # The markdown guidance block is not in the body.
        self.assertNotIn("Describe the problem.", result.stdout)

    def test_a_missing_required_field_stops_the_post(self) -> None:
        # version is required and is not filled. Nothing may be posted.
        result = run(
            "create",
            "--from-form", str(self.form),
            "--field", "problem=It crashes",
            "--dry-run",
        )
        self.assertEqual(result.returncode, 4)
        self.assertIn("required field(s) not filled", result.stderr)
        self.assertIn("version", result.stderr)
        # Nothing was posted, so the dry-run body is not printed.
        self.assertNotIn("Title:", result.stdout)

    def test_a_required_field_cannot_be_filled_with_an_empty_value(self) -> None:
        result = run(
            "create",
            "--from-form", str(self.form),
            "--field", "problem=It crashes",
            "--field", "version=",
            "--dry-run",
        )
        self.assertEqual(result.returncode, 4)
        self.assertIn("version", result.stderr)

    def test_an_empty_checkbox_renders_no_response(self) -> None:
        result = run(
            "create",
            "--from-form", str(self.form),
            "--field", "problem=It crashes",
            "--field", "version=1.0.0",
            "--dry-run",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        # No checkbox was chosen, so the field is empty.
        self.assertIn("_No response_", result.stdout)

    def test_a_dropdown_must_be_one_of_the_options(self) -> None:
        result = run(
            "create",
            "--from-form", str(self.form),
            "--field", "problem=It crashes",
            "--field", "version=1.0.0",
            "--field", "area=not-an-option",
            "--dry-run",
        )
        self.assertNotEqual(result.returncode, 0)

    def test_fields_lists_what_the_form_asks(self) -> None:
        result = run("fields", str(self.form))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("problem", result.stdout)
        self.assertIn("version", result.stdout)
        self.assertIn("area", result.stdout)
        self.assertIn("tried", result.stdout)
        self.assertIn("required", result.stdout)

    def test_fields_json_is_machine_readable(self) -> None:
        result = run("fields", str(self.form), "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        ids = {f["id"] for f in data["fields"]}
        self.assertEqual(ids, {"problem", "version", "area", "tried"})

    def test_a_title_is_required_for_a_form_without_one(self) -> None:        # Remove the title prefix from the form, then pass no --title.
        plain = self.dir / "plain.yml"
        plain.write_text(FORM.replace('title: "[Bug] "\n', ""), encoding="utf-8")
        result = run(
            "create",
            "--from-form", str(plain),
            "--field", "problem=x",
            "--field", "version=1",
            "--dry-run",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("title", (result.stderr + result.stdout).lower())


class StringLabelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.form = self.dir / "bug.yml"
        self.form.write_text(
            textwrap.dedent(
                """\
                name: Bug
                description: A form with a single label as a string
                labels: kind/bug
                body:
                  - type: input
                    id: a
                    attributes:
                      label: A
                """
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_a_single_label_string_is_applied_whole(self) -> None:
        # kubernetes/kubernetes writes `labels: kind/bug`. Splitting that
        # string into characters would apply the wrong labels.
        result = run(
            "create",
            "--from-form", str(self.form),
            "--title", "A title",
            "--field", "a=value",
            "--dry-run",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Labels: kind/bug", result.stdout)


class IssueTypeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.form = self.dir / "bug.yml"
        self.form.write_text(
            textwrap.dedent(
                """\
                name: Bug
                description: A form that names an issue type
                type: Bug
                body:
                  - type: input
                    id: a
                    attributes:
                      label: A
                """
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_the_form_issue_type_is_applied(self) -> None:
        # vitejs/vite names `type: Bug` at the top of its form.
        result = run(
            "create",
            "--from-form", str(self.form),
            "--title", "A title",
            "--field", "a=value",
            "--dry-run",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Type: Bug", result.stdout)

    def test_an_explicit_type_overrides_the_form(self) -> None:
        result = run(
            "create",
            "--from-form", str(self.form),
            "--title", "A title",
            "--field", "a=value",
            "--type", "Feature",
            "--dry-run",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Type: Feature", result.stdout)


class AssigneeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.form = self.dir / "bug.yml"
        self.form.write_text(
            textwrap.dedent(
                """\
                name: Bug
                description: A form that names assignees
                assignees: ["octocat"]
                body:
                  - type: input
                    id: a
                    attributes:
                      label: A
                """
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_the_form_assignees_are_applied(self) -> None:
        # The form schema has a top-level `assignees` key. Dropping it
        # would file the issue without the people the form named.
        result = run(
            "create",
            "--from-form", str(self.form),
            "--title", "A title",
            "--field", "a=value",
            "--dry-run",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Assignees: octocat", result.stdout)

    def test_an_explicit_assignee_overrides_the_form(self) -> None:
        result = run(
            "create",
            "--from-form", str(self.form),
            "--title", "A title",
            "--field", "a=value",
            "--assignee", "hubot",
            "--dry-run",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Assignees: hubot", result.stdout)
        self.assertNotIn("octocat", result.stdout)

    def test_assignees_may_be_a_single_string(self) -> None:
        plain = self.dir / "one.yml"
        plain.write_text(
            textwrap.dedent(
                """\
                name: Bug
                description: x
                assignees: octocat
                body:
                  - type: input
                    id: a
                    attributes:
                      label: A
                """
            ),
            encoding="utf-8",
        )
        result = run(
            "create",
            "--from-form", str(plain),
            "--title", "A title",
            "--field", "a=value",
            "--dry-run",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Assignees: octocat", result.stdout)


class PostGateTests(unittest.TestCase):
    """`create` posts only with --yes. Everything else prints the draft."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.form = self.dir / "bug_report.yml"
        self.form.write_text(FORM, encoding="utf-8")
        self.bindir = self.dir / "bin"
        self.bindir.mkdir()
        self.gh_log = self.dir / "gh.log"
        # A fake `gh` that records its arguments and prints a URL. It never
        # touches the network, so --yes can be tested without posting.
        gh = self.bindir / "gh"
        gh.write_text(
            "#!/bin/sh\n"
            f'echo "$@" >> "{self.gh_log}"\n'
            'echo "https://github.com/OWNER/REPO/issues/1"\n',
            encoding="utf-8",
        )
        gh.chmod(0o755)
        self.env = {"PATH": f"{self.bindir}{os.pathsep}{os.environ['PATH']}"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _create_args(self) -> list[str]:
        return [
            "create",
            "--from-form", str(self.form),
            "--title", "It crashes",
            "--field", "problem=It crashes on start",
            "--field", "version=1.2.3",
            "--field", "area=tui",
        ]

    def _gh_calls(self) -> str:
        return self.gh_log.read_text() if self.gh_log.exists() else ""

    def test_no_yes_prints_the_draft_and_calls_no_gh(self) -> None:
        # The default is safe: no --yes means nothing is posted.
        result = run(*self._create_args(), env=self.env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Title: [Bug] It crashes", result.stdout)
        self.assertEqual(self._gh_calls(), "")

    def test_dry_run_alone_also_calls_no_gh(self) -> None:
        result = run(*self._create_args(), "--dry-run", env=self.env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self._gh_calls(), "")

    def test_yes_and_dry_run_together_call_no_gh(self) -> None:
        # --dry-run wins: the pair can never post.
        result = run(*self._create_args(), "--yes", "--dry-run", env=self.env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self._gh_calls(), "")

    def test_yes_posts_the_issue_and_prints_the_url(self) -> None:
        result = run(*self._create_args(), "--yes", "--repo", "OWNER/REPO", env=self.env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self._gh_calls()
        self.assertIn("issue create", calls)
        self.assertIn("--title", calls)
        self.assertIn("--body-file", calls)
        self.assertIn("--repo OWNER/REPO", calls)
        self.assertIn("--label bug", calls)
        self.assertIn("issues/1", result.stdout)


if __name__ == "__main__":
    unittest.main()
