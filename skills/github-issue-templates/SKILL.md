---
name: github-issue-templates
description: Design, scaffold, check, and preview GitHub issue forms under .github/ISSUE_TEMPLATE/. Use when the user asks to add, create, write, or scaffold an issue template or issue form, when a repo has no issue template, when an existing form is rejected by GitHub, or when deciding which fields a form should ask for.
metadata:
  version: 1.3.1
  created: "2026-12-12"
  updated: "2026-12-11"
  sources:
    - url: "https://github.com/github/docs/blob/main/content/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema.md"
      sha: "e85b5032f062ca8a54c489139c221d25e31db885"
      synced: "2026-12-11"
      role: reference
    - url: "https://github.com/github/docs/blob/main/content/communities/using-templates-to-encourage-useful-issues-and-pull-requests/common-validation-errors-when-creating-issue-forms.md"
      sha: "255dc76b58f1438c775be86cc6252d53e773a15f"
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

# GitHub issue forms

A repository's issue form decides what a contributor is asked. Get it
wrong and every report arrives half empty, or the form is rejected
outright when a maintainer tries to save it.

Needs `python3` with `PyYAML`. Nothing else, and no network.

## The two file kinds

`.github/ISSUE_TEMPLATE/` holds two different things:

- A **form** is a `.yml` or `.yaml` file with `name`, `description` and a
  `body`. This is what a contributor fills in.
- `config.yml` is not a form. It sets `blank_issues_enabled` and the
  `contact_links` that point at places to ask instead.

The linter tells them apart.

## Check a form

```bash
python3 scripts/issue_templates.py lint .github/ISSUE_TEMPLATE
```

This applies the rules GitHub applies when a form is saved. It is
checked against 31 real forms from real repositories, so it does not
report a working form as broken.

The rules it enforces:

- `name` and `description` are required, and neither may be empty.
- `body` needs at least one field that is not `markdown`.
- Ids and labels must be unique.
- An id may contain only letters, numbers, `-` and `_`.
- Two labels that reduce to the same reference collide, unless one of the
  fields has its own id.
- `dropdown` and `checkboxes` need `options`, and the options must be
  unique and must not include `none` or a boolean.
- A key like `yes` or `no` is forbidden: YAML reads it as a boolean.
- The label of an `input` or `textarea` may not contain `password`.
- A `config.yml` may only carry `blank_issues_enabled` and
  `contact_links`, and a contact link must not still have the `OWNER/REPO`
  placeholder in its url.

Every rule here comes from GitHub's own list of
[validation errors](https://github.com/github/docs/blob/main/content/communities/using-templates-to-encourage-useful-issues-and-pull-requests/common-validation-errors-when-creating-issue-forms.md),
and the linter has been run against 76 real forms from 25 repositories
without reporting a working form as broken.

## Start a form

```bash
python3 scripts/issue_templates.py scaffold bug --out .github/ISSUE_TEMPLATE
python3 scripts/issue_templates.py scaffold feature --out .github/ISSUE_TEMPLATE
python3 scripts/issue_templates.py scaffold-config --out .github/ISSUE_TEMPLATE
```

Then change the fields to what the project actually needs, and lint the
result.

## See what a contributor sees

```bash
python3 scripts/issue_templates.py preview .github/ISSUE_TEMPLATE/bug_report.yml
```

This shows the chooser entry and then each field in order, with the
required ones marked. Use it to judge the form before shipping it.

## What a field can be

| Type | Use it for | Answer |
|---|---|---|
| `markdown` | Guidance shown next to the form | Not submitted |
| `input` | One line | A string |
| `textarea` | Several lines | A string |
| `dropdown` | A fixed set of choices | One option |
| `checkboxes` | Several choices, any number | The chosen options |
| `upload` | A file drop area | The file |

A field is addressed by its `id`. Give every field an id: the id is what
a URL prefills, and it is how the issue-create skill addresses it.

## Choosing the fields

The form decides what arrives, so ask only for what the project needs to
act. A good form collects an observed failure with evidence. It does not
collect a solution, an opinion, or a feeling.

For a bug report, the fields that earn their place:

- What the problem is, in the reporter's words.
- The exact version, commit, or release. Without it, a report cannot be
  matched to a change.
- Steps to reproduce, from a clean state.
- What they expected, and what happened instead.

Everything else is a cost on the reporter. Ask for it only when the
project will act on it.

Two things worth asking for and worth not asking for:

- **Ask for the version.** It is the field that makes a report actionable.
- **Do not ask for a suggested fix.** It anchors the maintainer on one
  solution and hides the other nineteen cases of the same problem.

Mark a field required only when the project genuinely cannot act without
it. Every required field is a contributor who gives up. A required
"expected behavior" field is often the one that is left empty, because
the reporter did not know it was different from what they wanted.

## Labels

```yaml
labels: ["bug", "needs-triage"]
```

A single label may also be written as a string, which is what
kubernetes/kubernetes does:

```yaml
labels: kind/bug
```

Only use labels that already exist in the repository. A label that does
not exist yet is created silently by `gh`, which is rarely wanted.

## Issue types

A form may name an issue type at the top level:

```yaml
type: Bug
```

vitejs/vite does this on its bug and feature forms. The issue-create
skill applies it. Only use a type the repository has already defined.

## The rules that bite

- A `markdown` block is shown next to the form and is **not** part of the
  issue body. It is for guidance, not for content.
- A `dropdown` option cannot be the word `none` and cannot be a boolean.
  `no` and `false` are fine; `none` and `True` are not.
- `default:` on a dropdown is the zero-based index of the option, not
  the option text.
- Every label must be different. Two fields with the label "Details" is
  a broken form, not a harmless repeat.
- A label of `Name?` and another of `Name???????` also collide: a field
  without an id gets its reference from its label, and both reduce to
  `name`. Give one of them an id.
- A key of `yes`, `no`, `on`, or `off` is forbidden at the top level.
  YAML reads it as a boolean, not as the string you meant.
- The label of an `input` or `textarea` may not contain `password`. The
  label is published with the issue, so it must not invite people to post
  credentials.
- `validations.required` is ignored on private repositories.

## Tests

```bash
python3 -m unittest discover -s tests
```

The rendering in this skill is checked against real issue bodies taken
from real repositories, so the form a contributor sees and the issue that
lands stay the same shape.
