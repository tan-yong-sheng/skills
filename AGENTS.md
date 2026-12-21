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

- `skills-draft/` is a working area. Only `skills/` ships.
  `skills-reference/` is a reserved working-area name; no such directory
  exists yet.
- Each skill is one job. If a skill is growing sections that another repo
  owns, move them rather than copying them.
- The top level is a fixed set of content directories, one per kind of
  content: `skills/`, `skills-draft/`, `mcp/`, `pages/`, `docs/`, `scripts/`.
  An MCP project goes under `mcp/`, a skill under `skills/`, a published static
  site under `pages/`. `.github/` holds the workflows and is not a content
  directory. See `docs/adr/0002-repository-layout.md`.

## Public pages

`pages/` holds the published site. The site root is the catalogue of shipped
skills and MCP bridges (`pages/index.html`). The NotebookLM MCP OAuth app
keeps its own page at `pages/notebooklm-mcp/index.html`, and its privacy
policy and terms of service sit at `pages/privacy.html` and
`pages/terms.html`. GitHub Pages publishes the whole `pages/` directory at
the site root. These pages are published content - no secrets, no placeholder
text, and the policy text must stay honest about what the tool does. The
catalogue lists the skills in `skills/` and the bridges in `mcp/`;
`skills-draft/` is not listed. See
`docs/adr/0003-catalogue-site.md`.

## Skill frontmatter

Every `SKILL.md` carries a `metadata` block. Beyond `version`, it records
where the skill came from so `bun run check:upstream` can tell whether the
upstream moved:

```yaml
metadata:
  version: 1.4.1
  created: "2026-12-12"   # first commit date of this file
  updated: "2026-12-11"   # last content change
  credits:                # the upstream skill we adapted (at most one)
    skill: pr
    author: mattpocock
    url: "https://github.com/mattpocock/skills/blob/main/skills/engineering/pr/SKILL.md"
    sha: "e484a8095543718ced436b9b49a8160ed4554000"  # upstream commit we synced from
    synced: "2026-12-01"                             # date of that sync
    role: source            # source = we carry its content; reference = inspired by it
  sources:               # reading material we consulted
    - url: "https://github.com/github/docs/blob/main/content/.../syntax-for-githubs-form-schema.md"
      sha: "e85b5032f062ca8a54c489139c221d25e31db885"
      synced: "2026-12-11"
      role: reference    # source = we adapted it; reference = we only read it
```

Rules:

- `sha` is the full 40-character upstream commit the local file reflects.
  For `credits` it is the commit the adaptation was taken from; for a
  `sources` entry it is the commit that was read. Pin the commit that
  existed at `synced`, not today's head - otherwise a later upstream change
  is invisible.
- `role: source` means upstream drift fails `bun run check:upstream`
  (exit 1). Use it only when the local file carries upstream content.
  `role: reference` is reported but does not fail. `credits.role` defaults
  to `source`; set it to `reference` when the skill is inspired by the
  upstream rather than a copy of it.
- A `sources` entry may stay a bare string for material that is not worth
  tracking; it is then reported as `unpinned`.
- Bump `version` (patch) when the skill's content or its upstream pins
  change, and keep `created`/`updated` as ISO dates.

Rationale, evidence for each skill's `role`, and known limitations live in
`docs/adr/0001-skill-upstream-sync-metadata.md`.
