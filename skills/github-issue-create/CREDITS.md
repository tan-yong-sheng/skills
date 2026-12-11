# Credits

This skill is a workaround for a missing `gh` feature: `gh issue create`
has no `--field` flag, so it cannot fill a YAML issue form. Delete it
when `gh` grows one. See the note in `SKILL.md`.

The workflow of filling a form and posting the issue with `gh issue
create --body-file` follows
[google-gemini/gemini-cli](https://github.com/google-gemini/gemini-cli)'s
`github-issue-creator` skill, which is the closest existing prior art.

The rendering rules it relies on live in the sibling `issue-templates`
skill. Those rules follow GitHub's own
[form schema](https://github.com/github/docs/blob/main/content/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema.md)
and
[validation-error list](https://github.com/github/docs/blob/main/content/communities/using-templates-to-encourage-useful-issues-and-pull-requests/common-validation-errors-when-creating-issue-forms.md)
in `github/docs`. They were derived by diffing output against real issue
bodies taken from vitejs/vite, home-assistant/core, golang/go and
nodejs/node.

`github/awesome-copilot`'s `github-issues` skill,
[NVIDIA/skills](https://github.com/NVIDIA/skills)' `mcore-create-issue`
and [Dimillian/Skills](https://github.com/Dimillian/Skills)' `github`
skill were read for the shape of a `gh` workflow and for how issue types
are set. No code was taken from any of them.
