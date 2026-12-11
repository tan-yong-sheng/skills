# Credits

The validation rules are GitHub's own. The authoritative list is
[Common validation errors when creating issue forms](https://github.com/github/docs/blob/main/content/communities/using-templates-to-encourage-useful-issues-and-pull-requests/common-validation-errors-when-creating-issue-forms.md)
in `github/docs`, and the field syntax comes from
[Syntax for GitHub's form schema](https://github.com/github/docs/blob/main/content/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema.md)
in the same repository. No text was copied from either.

The workflow of filling a form and posting the issue with `gh issue
create --body-file` follows
[google-gemini/gemini-cli](https://github.com/google-gemini/gemini-cli)'s
`github-issue-creator` skill, which is the closest existing prior art.
The field-rendering rules are not copied from there: they were derived
here by diffing this skill's output against real issue bodies taken from
vitejs/vite, home-assistant/core, golang/go and nodejs/node.

`github/awesome-copilot`'s `github-issues` skill and
[NVIDIA/skills](https://github.com/NVIDIA/skills)' `mcore-create-issue`
were read for the shape of an issue-creation workflow. Neither documents
the YAML form schema, and no code was taken from either.

The linter was checked against 76 real forms from 25 repositories. The
rules for a single label written as a string, and for a top-level
`type:` key, come from what those forms actually contain
(kubernetes/kubernetes and vitejs/vite respectively).
