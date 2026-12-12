# ADR 0001: Skill upstream-sync metadata

Status: accepted (2026-12-12)

## Context

Most skills in `skills/` are ports or adaptations of upstream skills hosted on
GitHub. Before this change there was no record of *which* upstream commit a
local skill reflected, so nobody could answer "did the upstream skill I copied
move since I synced?" without diffing by hand.

The first attempt stored the baseline in `scripts/.upstream-state.json`,
gitignored and machine-local. That fails the two cases that matter: a fresh
clone has no baseline, and CI has no baseline. The pin has to live in the
repository, in the file it describes.

## Decision

Every `SKILL.md` records its upstream provenance in `metadata`, using the
YAML shape documented in `AGENTS.md` ("Skill frontmatter"):

- `credits` - the one upstream skill we adapted or was inspired by (at most
  one per skill).
- `sources` - reading material we consulted.
- Each entry carries `url`, `sha` (full 40-char upstream commit), `synced`
  (ISO date), and `role`.

`role` has two values:

- `source` - the local file carries upstream content. Upstream drift fails
  `bun run check:upstream` (exit 1).
- `reference` - we only read it, or we were inspired by it without carrying
  its content. Upstream drift is reported, exit stays 0.

`credits.role` defaults to `source`. Set it to `reference` when the skill is
inspired by the upstream rather than a copy of it (see `review-pr-feedback`
below).

`scripts/check-upstream.ts` compares each `sha` against the newest commit
touching that path (`gh api repos/<owner>/<repo>/commits?path=...`) and
reports per source. `bun run check:upstream -- <skill>` scopes the run.

## Why the pin is the commit at sync time, not today's head

Pinning to today's head would make the check always pass and hide real drift.
The honest pin is the upstream commit that existed when the local file was
last reconciled. For `review-pr-feedback` this immediately paid off: upstream
`t3dotgg/tstack` `babysit-pr` moved `6efae36 -> 1a1d7b0` on 2026-12-05, five
days after our 2026-11-30 sync, and the checker reported `OUTDATED` on the
first run.

## Why `role` exists

A blanket "any upstream change is bad" rule produces noise. The roles were
assigned from evidence, not guesswork: each local body was diffed against its
upstream at the pinned commit, counting substantive lines (non-blank,
non-heading) present verbatim.

| skill | upstream | overlap | role | why |
|---|---|---|---|---|
| agent-run-forensics | alirezarezvani/claude-skills | 40/43 | source | near-verbatim copy |
| statechart | backnotprop/pstack | 64/68 | source | near-verbatim copy |
| terminal-browser | zenbu-labs/terminal-browser | 25/25 | source | verbatim copy |
| write-pr | mattpocock/skills | 7/85 | source | rewrite of the same job (writing a PR) |
| review-pr-feedback | t3dotgg/tstack | 2/79 upstream, 6/45 local | reference | different job (see below) |
| github-issue-create | 5 upstreams | 0 | reference | own tool, read for guidance |
| github-issue-templates | 6 upstreams | 0 | reference | own tool, read for guidance |

The `github-issue-*` skills' own `CREDITS.md` files state "No code was taken
from any of them", which is why every `sources` entry there is `reference`.

## The `review-pr-feedback` case

This one needed a judgement call, so it is recorded here rather than left
implicit.

Upstream `t3dotgg/tstack` `babysit-pr` and our `review-pr-feedback` share
2 of 79 upstream substantive lines (3%), and 6 of 45 local lines (13%).
Verbatim overlap alone is not the deciding factor, because most of this repo's
skills are rewrites. The deciding factor is **same job or different job**:

- upstream `babysit-pr` = *monitor* a PR: watch for new checks and comments,
  act on them, keep the PR alive until green. Built on `watch_pull_request`
  (T3 Code) or `scripts/pr-wait`.
- our `review-pr-feedback` = *manage review threads*: list unresolved
  threads, reply to one, resolve one. Built on a custom `scripts/pr-threads`
  GraphQL tool.

Different sections (upstream: Waiting / rate limits / Reviews / Base branch
and merging; ours: Listing / Resolving a thread / Replying / Tests), zero
shared tooling, zero shared command surface. Our skill took the *idea* and
built a different, narrower tool.

So it is `role: reference`. An upstream change to the watching protocol must
not be able to fail our build.

The upstream diff that first triggered the alert (+6/-4: "prove each fix
before pushing, commit a new test only if it clears the repo's testing bar")
is a *review-round* rule - a `babysit-pr` concern, not a thread-listing
concern. **No change to our skill was warranted.** The pin stays at
`6efae36` (the state we read), and the checker now reports the drift as
`reference-moved` (informational) instead of failing.

By contrast `write-pr` is a rewrite *of the upstream skill itself* - same job,
so `source` is correct there, and its upstream drift is a "re-read upstream"
prompt.

## Consequences

- The check is self-contained: it works on a fresh clone and in CI with no
  local state. `gh` must be authenticated (already required by the repo's
  other scripts).
- Only GitHub `blob`/`tree` URLs are checked. Non-GitHub sources (e.g. the
  callstack docs in `skills-draft/simlock-setup`) are reported as `skipped`.
- The check is path-granular: it asks whether the upstream *file* moved, not
  whether the local file is still correct. A `source` drift is a prompt to
  review, and the reviewer decides whether the local adaptation needs the
  change.
- It does not verify content equality. Two files can share a `sha` pin and
  still diverge intentionally (that is the point of an adaptation).

## Alternatives considered

- **Pin the sha inside the URL** (`/blob/<sha>/...`). Rejected: it works for
  `credits.url` (three skills already did it) but cannot express `role`,
  `synced`, or a `sources` list cleanly, and it makes the URL lie about being
  a stable link.
- **A `date_created`-style field as the check key.** Rejected: dates do not
  compare across repos. Upstream commit dates and local edit dates are
  different axes, so a date-only check produces false drift. Dates stay as
  human-facing metadata (`created`, `updated`, `synced`); the machine check
  uses `sha`.
- **Content hashing.** Rejected for now: our skills are adaptations, so a
  byte-for-byte comparison would flag every intentional divergence. The
  verbatim-overlap table above is the evidence that content comparison would
  be noise for most skills.

## Open follow-ups

- No CI wiring yet: the repo has no remote and no CI config. A pre-push hook
  or a scheduled workflow is a separate decision.
- `write-pr` is `source` against `mattpocock/skills`. Its overlap is low
  (7/85) but the job is the same, so upstream drift there is worth a look.
  Unverified since the last upstream move.
