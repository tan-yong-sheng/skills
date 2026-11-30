---
name: setup-pr-gates
description: Install the mechanical PR gates a repo needs so code review and verification survive an agent forgetting prose rules. Sets GitHub branch protection with required checks and conversation resolution, git pre-commit and pre-push hooks using whatever tool the repo already has (lefthook, husky, the pre-commit framework, or raw hooks), installs the server-side review and secret-scanning checks that branch protection points at, and creates a verification skill when a project's correctness cannot be shown by existing tests. Use for /setup-pr-gates, "set up PR gates", "add branch protection", "add a pre-push hook", "make the repo enforce checks", or when a repo has no CI gate and no hooks.
metadata:
  credits:
    skill: setup-pre-commit
    author: Matt Pocock
    url: "https://github.com/mattpocock/skills/blob/main/skills/misc/setup-pre-commit/SKILL.md"
    note: "Delegated to, not adapted from: Step 4 ('Rules that hold for every tool') sends husky/lint-staged/prettier details to this skill when available."
  sources:
    - https://claude.dev/blog/solving-code-review-at-anthropic
    - https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification
    - https://claude.dev/blog/automating-eval-design-and-hillclimbing
---

# Setup PR Gates

Written rules about reviewing, babysitting, and verifying are skipped in practice. Five
magpie rules required exactly that and sessions still bypassed them (pi:01a20336 skipped
the review skills; PR #128 and PR #150 shipped with open bot threads). This skill installs
the layers that cannot be skipped, in the order that makes each one stick.

Guideline sources: claude.dev/blog/solving-code-review-at-anthropic,
claude.dev/blog/how-the-claude-code-team-thinks-about-verification,
claude.dev/blog/automating-eval-design-and-hillclimbing.

## The ordering rule

Server-side beats hooks beats instructions. Put the true blocker where the agent cannot
reach it, then the fast feedback where the agent reads stderr, then the prose.

| Layer | Bypassable? | Job |
|---|---|---|
| Branch protection (GitHub) | No | The PR cannot merge with red checks or open threads |
| Pre-push hook | `git push --no-verify` | Full verification before anything leaves the machine |
| Pre-commit hook | `git commit --no-verify` | Fast checks on staged files only |
| Written rules | Silently | Point at the layers above, never restate them |

Agents under pressure do reach for `--no-verify`. That is why the blocker belongs on the
server and hooks are the feedback layer, not the enforcement layer.

## Step 1: Detect the repo

```bash
git remote get-url origin
gh auth status
gh repo view --json nameWithOwner,defaultBranchRef
```

Stop and report if there is no remote or no `gh` auth. A repo with no CI yet is not a
blocker — step 3 installs it. What must never happen is a required status check that names a
check which never runs: that blocks every PR forever.

Find the real check names. Required checks must match exactly:

```bash
gh api "repos/{owner}/{repo}/commits/{sha}/check-runs" > /tmp/check-runs.json
python3 scripts/detect_checks.py < /tmp/check-runs.json
```

The script prints the exact names, sorted and deduplicated, and exits 3 when the commit ran no
checks at all — that exit code means "no CI yet, go to step 3", not "zero required checks".

Use the names of the *required* jobs, not every job. If the repo already has protection, keep
only the names it already requires, and check that each one actually ran:

```bash
gh api "repos/{owner}/{repo}/branches/{branch}/protection" > /tmp/protection.json
python3 scripts/narrow_to_required.py --check-runs /tmp/check-runs.json \
  --required-contexts /tmp/protection.json
```

Exit 5 from that script means a required check did not run on this commit. Fix the workflow
or the required-context list before writing anything — a required check that never runs blocks
every PR forever. If the repo has no CI yet, say so and go to step 3 — do not invent a check
name for step 2 — never invent a check name that does not run.

## Step 2: Branch protection — the unbypassable gate

This is the port of "a PR can't merge while any finding is open". Set it on the default
branch with `gh api repos/{owner}/{repo}/branches/{branch}/protection -X PUT`, or build
the payload with `python3 scripts/build_protection.py --checks "<names>" --branch main
--conversation-resolution true` so the field names cannot drift.

Two rules cannot be skipped:

- `required_conversation_resolution: true` is the field that makes "every finding has to
  be answered" mechanical instead of a request. It is a **top-level** field of the
  protection object, not a member of `required_pull_request_reviews` — put it there and
  the PUT is rejected.
- At least one required check must be the review check from step 3. Protection that names
  only lint and tests leaves "a review happened" unenforced.

`required_approving_review_count: 0` keeps the change reversible; `enforce_admins: false`
keeps the owner's escape hatch. If the repo already has protection, read it first and
merge your change in — never clobber settings you did not set.

Before you write: run the preflight and let it refuse.

```bash
python3 scripts/gate_preflight.py <<'JSON'
{"owner": "<owner>", "repo": "<repo>", "remote_url": "<origin>",
 "authenticated_login": "<gh api user --jq .login>", "default_branch": "main",
 "has_ci": "true", "detected_checks": "<names>", "protection_exists": "false",
 "is_fork": "false", "target_is_protected_branch_of_other_repo": "false",
 "read_only_host": "false"}
JSON
```

Exit 0 means ALLOW; exit 4 means REFUSE, one reason per line. The full payload, the
field-by-field notes and the refusal list are in
[Branch protection and the preflight](references/branch-protection.md).


## Step 3: Put the review on the server

Hooks catch what a machine can decide. A code review is a judgement, so it belongs where
the agent cannot skip it and cannot see it coming: a required check on the PR, run by a
reviewer that has never read the session which wrote the code.

Three rules for this layer:

- **A review only the author agent ran is not evidence that a review happened.** Local
  review skills are the fast loop; the required check is the gate.
- **A run that did not happen is not a pass.** If the review step could not run — no
  secret, a timeout, a rate limit — the check must fail loudly. "No findings" and "never
  looked" must never look the same in the log.
- **Deterministic checks ride in the same job.** Secret scanning and dependency review
  cannot be argued with, so they run next to the review.

Choosing the reviewer is a setup-time decision made from evidence (the Martian
code-review benchmark is one input, not a verdict), recorded in a comment above the job
and one line in `AGENTS.md`. If the constraints bite — no third-party egress, no
per-seat cost, your own model — the default is OpenCodeReview, pinned by action SHA and
`ocr_version`.

The full procedure — the benchmark filter, the OCR workflow YAML, the deterministic half
(gitleaks + dependency-review, never trivy), and what to do when there is no LLM secret —
is in [Putting the review on the server](references/review-server.md).

## Step 4: Hooks — use whatever the repo already has

**Detect before you install.** A repo that already pays for husky or lefthook should keep
it. Switching hook tools in the same change that adds gates hides which change broke what,
and a migration is its own piece of work with its own review.

```bash
# lefthook — config at the git root, any of these names
ls lefthook.yml .lefthook.yml .config/lefthook.yml 2>/dev/null
# husky
ls -d .husky 2>/dev/null
grep -E '"(husky|lint-staged|lefthook|simple-git-hooks)"' package.json 2>/dev/null
# pre-commit framework
ls .pre-commit-config.yaml 2>/dev/null
# raw git hooks — exclude the samples, they are not real hooks
ls .git/hooks/ 2>/dev/null | grep -v '\.sample$'
```

| Found | Tool | Where the config lives |
|---|---|---|
| `lefthook.yml` and friends | lefthook | git root, tracked |
| `.husky/` or `husky` in `package.json` | husky | `.husky/pre-commit`, `.husky/pre-push` |
| `.pre-commit-config.yaml` | pre-commit framework | that file |
| only `.git/hooks/*` | raw git hooks | **not tracked** |
| nothing | — | install lefthook |

**Respect what you find:**

- Never overwrite an existing hook config. Read it, find the gap — usually nothing in
  `pre-push`, or no file-size or secret guard — and add only that.
- If the repo uses husky, keep using husky. Do not migrate tools as a side effect.
- Raw `.git/hooks` are not version controlled, so every clone lacks them and the gate
  exists on one machine only. Report that and offer to move it to lefthook or husky; do not
  delete the files silently.
- If nothing exists, install lefthook: one tracked file at the git root, no per-developer
  install drift, and the same commands can run in CI.

Then add the missing half. `pre-commit` stays fast and staged-only; `pre-push` carries
everything expensive.

### Hook tool configurations

Use the matching recipe in [Hook tool recipes](references/hooks.md):
- `lefthook` → tracked `lefthook.yml`.
- `husky + lint-staged` → `.husky/pre-commit` and `.husky/pre-push`.
- raw hooks → `.git/hooks` (machine-local; report that clones do not inherit them).
- pre-commit framework → `.pre-commit-config.yaml`.

Do not copy a recipe for a different tool or replace an existing config.

### Rules that hold for every tool

- `pre-commit` must stay under ~5 seconds and touch only staged files. Never run the full
  test suite here — slow hooks teach the agent to bypass them.
- `pre-push` is where tests, build, and typecheck live. This is the last moment before the
  work is public.
- Never make a hook depend on the network. A hook that flakes on a registry outage gets
  bypassed permanently.
- Never put an LLM review in a hook — see below.
- If a `setup-pre-commit` skill is available, run it for the husky/lint-staged/prettier
  details instead of duplicating them here.

### What does not belong in a hook

An LLM review. It needs the network, a model that can time out, and minutes of wall clock,
and a hook that fails for any of those reasons gets disabled within a week — a disabled gate
looks installed and does nothing. Deterministic security does belong here: secret scanning,
dependency review, and a block on paths the repo has marked sensitive. Judgement belongs on
the server, in the required check from step 3.

The test for anything new: can a machine decide it, offline, in under a second? Hook. Does it
need a model or a network round trip? Server.

### Lessons that cost real debugging time

These come from `~/.pi/agent/lefthook.yml`, where each one was learned by a hook that
silently did nothing:

1. **`root:` is resolved before the command runs, and the hook fails outright if that
   directory is absent** — `fork/exec /usr/bin/sh: no such file or directory`. That is worse
   than no check. Omit `root:` for anything that lives at the git root.
2. **lefthook runs commands alphabetically regardless of declaration order.** When order
   matters, chain with `&&` inside one command instead of relying on the list.
3. **git exports `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE` into pre-push hooks**, which
   can point a nested command at the wrong repository. Scrub them: `env -u GIT_DIR ...`.
4. **A hook that finds no config exits 0 and silently does nothing** — it reads as "the gate
   ran and passed". Run `lefthook dump` after any config edit.
5. **The escape hatch is `LEFTHOOK=0 git push`.** Document it; a gate with no documented way
   out gets bypassed with `--no-verify` and no record.
6. **Hook and CI are different gates, not duplicates.** The hook runs on the machine making
   the commit with no network round trip; CI runs on the branch and PR triggers.

### The file-size guard, and why the message matters

Copy the shape of Matt Pocock's prompt-of-the-day hook: block staged files over a
token budget, skip lockfiles and codegen, and **print the fix in the error**. For an agent,
stderr is the instruction. `file too large` gets `--no-verify`; `split foo.ts along its
existing section boundaries, then re-stage` gets fixed.

Call this script from whichever hook you installed above.

```bash
#!/usr/bin/env bash
# scripts/check-file-size.sh — fail with the remedy, not just the complaint.
# Uses words as a cheap proxy. If the project already has a token counter, call it here.
set -euo pipefail
budget_words=$(( 5000 * 4 / 3 ))   # ~5000 tokens, assuming ~1.3 words per token
for f in "$@"; do
  case "$f" in *lock*|*generated*|*codegen*) continue ;; esac
  words=$(wc -w < "$f")
  if (( words > budget_words )); then
    echo "ERROR: $f is ${words} words (budget ~${budget_words}, about 5000 tokens)." >&2
    echo "Split it along its existing section boundaries, keep the public API in an index" >&2
    echo "file that re-exports, then re-stage. Do not raise the budget to make this pass." >&2
    exit 1
  fi
done
```

## Step 5: Verification that cannot be faked

Read claude.dev/blog/how-the-claude-code-team-thinks-about-verification before choosing
test types. The short version:

- **E2E first.** It is the only test type that is hard to fool — either the flow works or
  it does not, and it gives a definite done criterion.
- Property and differential tests where the invariant matters more than the example.
- Cheap checks run first; the heavy ones run before the change is committed.
- Flaky tests are fixed or deleted, never retried until green. A flaky suite teaches the
  agent to re-run instead of fix.
- **Three fix rounds, then a human.** If a check is still failing after three rounds, stop
  and escalate. Do not start a fourth.

**When to create a verification skill.** The trigger is: the change's correctness cannot be
shown by the existing tests or build. A unit test can pass while the feature is broken;
only a driven app proves it. At that point, once per project, create a `verify` skill that
drives the app the way a user does, and reference it from `AGENTS.md` so it fires before
every commit. Use the `create-verification-skill` skill for that. Do not create one per
task, and do not create one for a project whose tests already prove behavior.

## Step 6: Wire the workflow that uses the gates

The gates only help if the agent walks through them. Name the existing skills rather than
restating them:

- Before merge: `open-code-review` and `security-audit`, depth scaled by blast radius, then
  `merge-risk` for the tier. This is the fast loop, not the gate — the gate is the review
  check from step 3.
- After push: `babysit-pr`. Do not write a watcher, polling loop, or `sleep` loop.
- Every review thread gets a reply and a resolution, including bot threads.

### Three counters, not one

"A three-round cap" as a single number quietly starves the other loops. Keep three separate
counters, each capped at three:

| Loop | Counts | At three |
|---|---|---|
| Review | reviewer pass → fixes → re-review | Ask the author to reconsider the approach |
| Verification | check → fix → check | Escalate to a human |
| Security | finding → fix → re-scan | Block the merge until a person signs off |

Each cap ends the same way: stop re-running the same check and re-read the problem. A fourth
round of the same check is not more evidence.

- **Re-review only the diff since the last round.** Reviewing the whole branch again finds the
  same pre-existing issues and buries the new ones.
- **Never re-post a finding that is already open.** Carry its id forward and mark it fixed or
  contested. One team's CLI PR went through fifty-plus rounds because the reviewer kept
  re-reporting what was already known.

### REVIEW.md

Optionally, and best written by the code owner, a `REVIEW.md` at the repo root tells every
reviewer — bot or human — what the setup cannot infer: what failure looks like in this repo,
the nits to cap, the paths to skip, the paths that always need a person, and "cite file and
line as evidence; if you cannot, say what you checked". Read it before reviewing. It is the
only place repo-specific judgement belongs — never a keyword list hardcoded in a shared gate.

If the repo has an `AGENTS.md` or `CLAUDE.md` with a PR section, check it points at these
gates and does not contradict them. If it has no PR section, add one short paragraph naming
the gates and the skills — do not paste the whole procedure in.

## Step 7: Prove the gates work

A gate nobody has seen fail is a gate nobody trusts. Verify both directions.

Branch protection, read back:

```bash
gh api "repos/{owner}/{repo}/branches/{branch}/protection" \
  --jq '{checks: .required_status_checks.contexts, resolve: .required_pull_request_reviews.required_conversation_resolution}'
```

Hooks, both directions. Break something small, confirm the hook stops it, undo, confirm it
passes:

```bash
lefthook run pre-commit    # or: npx husky, or run .git/hooks/pre-push by hand
git push --dry-run         # confirm the hook is wired into the real push path
```

Use whichever runner matches the tool you found in step 4. `lefthook run` only exists for
lefthook; for husky, invoke the hook script directly.

Report what you installed, what you deliberately did not install, and the one command that
proves each gate is live.
