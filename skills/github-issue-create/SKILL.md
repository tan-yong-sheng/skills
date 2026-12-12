---
name: github-issue-create
description: File a GitHub issue against a repository that ships YAML issue forms in .github/ISSUE_TEMPLATE/. Use when the user asks to open, file, or raise an issue, to report a bug or request a feature, in such a repository, or when an issue must respect that repository's own issue form. `gh issue create` cannot fill a YAML form, so this skill renders the form's body itself and posts it. For a repository with no YAML form, plain `gh issue create --body-file` is enough and this skill is not needed.
metadata:
  version: 1.4.1
  created: "2026-12-12"
  updated: "2026-12-11"
  sources:
    - url: "https://github.com/github/docs/blob/main/content/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema.md"
      sha: "e85b5032f062ca8a54c489139c221d25e31db885"
      synced: "2026-12-11"
      role: reference
    - url: "https://github.com/google-gemini/gemini-cli/blob/main/.gemini/skills/github-issue-creator/SKILL.md"
      sha: "0063581e47cbe8c98628b0162a40101f852eddd2"
      synced: "2026-12-11"
      role: reference
    - url: "https://github.com/github/awesome-copilot/blob/main/skills/github-issues/SKILL.md"
      sha: "5c41b09e01a9987895231cd8e9472befaf7e3155"
      synced: "2026-12-11"
      role: reference
    - url: "https://github.com/NVIDIA/skills/tree/main/skills/mcore-create-issue"
      sha: "416539cb3ce46f17706072b1571369c11bd1a49e"
      synced: "2026-12-11"
      role: reference
    - url: "https://github.com/Dimillian/Skills/blob/main/github/SKILL.md"
      sha: "3db84e63d050ffd212537e61628a128365ec793f"
      synced: "2026-12-11"
      role: reference
---

# Create a GitHub issue

Open an issue that a maintainer can act on: the repository's own form is
filled in, the body matches what GitHub itself would render, and nothing is
posted before it has been read.

Needs `python3` with `PyYAML`, and an authenticated `gh` (2.x) on `PATH`.
Only `github.com` is supported.

This skill imports `issue_form.py` from the sibling issue-templates skill
(one level up, at `../issue-templates/scripts/` or
`../github-issue-templates/scripts/`). Copy both skill folders together,
or the import fails.

## Why a script

`gh issue create` cannot fill a YAML issue form. It has no `--field` flag,
and its `--template` flag only understands the legacy Markdown templates.
A repository that ships `bug_report.yml` therefore cannot be filed against
with `gh` alone.

So the body is rendered here, then posted with `--body-file`. The rendering
matches GitHub's own, which is checked by a differential test against real
issue bodies taken from real repositories.

This skill is a workaround for a missing `gh` feature. It renders the body
and checks that required fields are filled, but it does not enforce the
full form schema: that is `issue-templates`' job. Delete this skill when
`gh issue create` gains a `--field` flag, because at that point `gh` can
fill the form itself and none of this rendering is needed.

## Never post without reading it first

Posting an issue is public, notifies watchers, and cannot be undone.

`create` prints what would be posted and stops. It posts only when you
pass `--yes`. Read the draft first, every time. Never post "to see what
happens".

`--dry-run` is accepted as an explicit way to say the same thing, but it
is not required: not passing `--yes` is enough.

## The workflow

### 1. Find the form

```bash
python3 scripts/issue_create.py list --repo OWNER/REPO
```

This lists what is in `.github/ISSUE_TEMPLATE/`. A `.yml` file is an issue
form; a `.md` file is a legacy Markdown template.

If the list is empty, there is no YAML form to fill. Stop using this
skill and post with plain `gh issue create --body-file`; see "Without a
form" below.

### 2. Read what the form asks for

```bash
python3 scripts/issue_create.py fields .github/ISSUE_TEMPLATE/bug_report.yml
```

The output gives each field's id, type, whether it is required, its
description, and its options for a dropdown or checkbox group.

### 3. Fill the form

```bash
python3 scripts/issue_create.py create \
  --from-form .github/ISSUE_TEMPLATE/bug_report.yml \
  --title "Short summary of the problem" \
  --field version="v1.2.3" \
  --field steps="1. open the app\n2. click settings" \
  --field package-manager="pnpm" \
  --dry-run
```

Rules that matter:

- A field is addressed by its `id`. A field with no id is addressed by its
  label.
- The title comes from the form's `title` prefix. Pass a title that does
  not already start with it and the prefix is added.
- A required field that is left empty stops the run and nothing is posted.
- A dropdown value must be one of its options.
- A checkbox group takes one `--field` per ticked option, because option
  labels contain commas:

  ```bash
  --field checkboxes="Follow our [Code of Conduct](https://example.com/coc)" \
  --field checkboxes="Read the [Contributing Guidelines](https://example.com/c)"
  ```

  Leaving a checkbox group out renders it as an unticked list, which reads
  as "the reporter ticked nothing".

### 4. Read the draft, then post

```bash
python3 scripts/issue_create.py create ... (same flags, with --yes)
```

The URL of the new issue is printed.

## Without a form

A repository with no YAML form does not need this skill. Write the body
yourself and post it with `gh`:

```bash
gh issue create --repo OWNER/REPO --title "..." --body-file /tmp/issue-body.md
```

Never pass the body with `--body` on the command line: it mangles
backticks and newlines. Use a file.

The script also accepts this case, for callers that already have the
script loaded:

```bash
python3 scripts/issue_create.py create \
  --title "..." \
  --body-file /tmp/issue-body.md \
  --repo OWNER/REPO
```

This prints the draft. Add `--yes` to post it. `--dry-run` also works and
means the same thing here.

Write the body to a file. Passing Markdown through `--body` on a command
line mangles backticks and newlines.

## What the body looks like

The rendered body is the same shape GitHub produces for a form submission:

- Each answered field becomes a `### <label>` heading with the answer
  under it.
- A field left empty reads `_No response_`.
- A `markdown` block in the form is guidance shown next to the form. It is
  not part of the body and is not rendered.
- A textarea with a `render:` hint is fenced in that language.
- A checkbox group is a Markdown task list.
- A dropdown is the chosen option, verbatim.

## Before posting, check

- The title names the problem, not the fix. It is what people scan.
- The reproduction is a link or a sequence someone else can follow.
- Logs and output have no tokens, keys, or passwords in them.
- Every required field is filled.
- The issue is not a duplicate: search first.

```bash
gh issue list --repo OWNER/REPO --search "in:title <keyword>" --limit 10
```

## Labels and issue types

The form's `labels` are applied automatically when the form defines them.
Pass `--label` to override. Only add a label that already exists in the
repository; `gh` accepts a new one by creating it, which is rarely what
you want.

The form's top-level `type` is applied as the issue type, the same way
`gh issue create --type` does. vitejs/vite names `type: Bug` at the top
of its bug form. Pass `--type` to override it.

The form's top-level `assignees` is applied the same way, through
`gh issue create --assignee`. A form that names assignees files the
issue already assigned. Pass `--assignee` to override.

The form's `projects` key is not applied. Its value is an
owner/project-number reference such as `golang/29`, while
`gh issue create --project` takes a project title, so the two do not
match. Add the issue to a project yourself if the form asks for one.

A single label or assignee may also be written as a string, which is
what kubernetes/kubernetes does with `labels: kind/bug`.

## Other commands

```bash
python3 scripts/issue_create.py show 123 --repo OWNER/REPO
```

Prints an issue's title, body, labels and URL. Useful for checking what a
form produced, or for filling in the details of an issue that a human
started in the browser.

## Notes

- `gh issue create` also supports `--parent`, `--blocked-by`, `--blocking`
  and `--type` for sub-issues and issue types. This script does not wrap
  those; call `gh` directly when you need them.
- The tests need PyYAML too:

  ```bash
  python3 -m unittest discover -s tests
  ```

- If PyYAML is not installed, the script exits with code 3 and says so.
  Either install it (`python3 -m pip install pyyaml`) or run the script
  without touching the system environment:

  ```bash
  uv run --with pyyaml python scripts/issue_create.py ...
  ```
