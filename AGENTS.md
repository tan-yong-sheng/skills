# AGENTS.md

Agent instructions for this repo.

## What this repo is

A collection of skills. Each skill in `skills/` is a self-contained,
user-facing guide that an agent loads to do one job well.

## Skill hygiene

Skills in this repo are user-facing: **how to call something, what it
returns, what the contract looks like.** Do not document OpenCLI adapter
internals, CDP browser behaviour, or site-specific failure modes here.

The boundary:

| Belongs in a skill | Belongs with the infrastructure |
|---|---|
| How to invoke the command | Adapter patches and workarounds |
| Flags, arguments, output shape | Browser-layer quirks and recovery |
| The answer contract | Site failure modes and quotas |
| Usage examples | Where the transport code actually lives |

Reasoning: the two directories have different owners and different
lifetimes. A skill must stay readable and stable for the people and agents
using it. The infrastructure changes when a site changes its DOM; when that
happens, a skill that documented it would go stale and would need editing
too, and the two edits would drift apart.

**When a skill run fails for a reason that is not the skill's fault**, write
the diagnosis where the code that caused it lives, and leave a one-line
pointer in the skill. Example: `skills/web-advisors/` points at
`~/.opencli/docs/notes/web-advisors-browser-faults.md` for the browser-layer
failures that look like an unhelpful model.

**The test:** if a line would still be true after the underlying tool is
replaced, it can stay in the skill. If it describes how the tool works
internally, it moves.

## Rules

- `skills-reference/` and `skills-draft/` are working areas. Only
  `skills/` ships.
- Each skill is one job. If a skill is growing sections that another repo
  owns, move them rather than copying them.
