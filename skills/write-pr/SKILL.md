---
name: write-pr
description: Write the body of a GitHub pull request. Use before running `gh pr create` or editing a PR body, when a change needs a Summary, Evidence, Testing, Risk, How to revert, and Merge Danger sections that review bots can act on.
metadata:
  version: 1.0.0
  created: "2026-12-01"
  updated: "2026-12-01"
  credits:
    skill: pr
    author: mattpocock
    url: "https://github.com/mattpocock/skills/blob/main/skills/engineering/pr/SKILL.md"
    sha: "e484a8095543718ced436b9b49a8160ed4554000"
    synced: "2026-12-01"
---

# PR body

A PR body is read by review bots before any human. They decide approve,
request changes, or defer based on what the body states: what changed, what
proves it works, what could break, and how to undo it. Write all six
sections; a section that genuinely does not apply gets one line saying so,
not silence.

The template is ASCII only: no em dashes, arrows, or other non-ASCII
punctuation, because pi output is read in terminals where ambiguous-width
glyphs misalign.

## Template

```markdown
## Summary

<diagram, diff-sketch, or tree>

## Evidence

- **Before:** <screenshot/output/failing test run>
  **After:** <screenshot/output/passing test run>

## Testing

<commit SHA, exact commands with expected output, what is covered and not covered>

## Risk

<Low | Medium | High, failure mode, how you would notice, what would raise it>

## How to revert

<fastest mitigation if this breaks prod>
<state a revert will not undo: migrations, flags, rows, caches; or "none">
<verify-after-revert check>

## Merge Danger

**Door:** <one-way or two-way>

<optional: description>

**Blast Radius:** <one-word description>

<optional: potential ramifications of merge>
```

## Section rules

- **Summary** shows the shape of the change, not a prose retelling. A diff
  sketch, a tree of touched modules, or a small diagram beats a paragraph.
- **Evidence** is the artifact: screenshots, command output, failing-then-
  passing test runs. If a check is covered by CI, point at the check; do not
  paste CI logs.
- **Testing** is the coverage statement: the commit SHA tested, the exact
  commands run and their expected output, and what is covered versus what is
  not. Evidence and Testing overlap is fine - when the same run proves both,
  Testing is one line pointing at the Evidence entry.
- **Risk** names the failure mode, how you would notice it in production,
  and what observation would raise the rating. "Low" needs a reason too.
- **How to revert** does not list revert commands: the merge commit does not
  exist yet at `gh pr create` time, and a squash merge makes `git revert`
  mechanically identical for every PR. Keep the three lines: fastest
  mitigation, state a revert will not undo, verify-after-revert check.
- **Merge Danger** is the door (one-way: data written, APIs changed,
  migrations applied; two-way: code only) plus a one-word blast radius.
  Review bots weight these two fields heavily; fill them even when the answer
  is "two-way, one file".

## Before editing an existing body

Re-read the current body first (`gh pr view <N> --json body`); review bots
may have rewritten it since you last looked.
