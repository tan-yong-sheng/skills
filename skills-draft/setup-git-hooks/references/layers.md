# What each published workflow puts in which layer

Three sources, read directly. This is what each one actually does, not what
their skill files claim to do.

## mattpocock

Six repos, four hook setups. There is no single "mattpocock hook config";
there is a house pattern that shows up in each repo.

**Husky v9 in most repos.** The hook file has no shebang - it is a bare
command list. `sandcastle/.husky/pre-commit` is the whole file:

```sh
# No lint-staged backup stash: refs/stash is shared by every worktree, so
# parallel commits race on it. See scripts/check-no-partially-staged.mjs.
node scripts/check-no-partially-staged.mjs
npx lint-staged --no-stash
```

`sandcastle` and `course-video-manager` set the npm `prepare` script to
`husky`, which is what installs the hooks on every install. `cookout` has no
`prepare` script, because it does not use Husky.

**lefthook in `cookout`**, because it needs parallel jobs and per-glob scoping.
`cookout/lefthook.yml`:

```yaml
output:
  - execution_out
pre-commit:
  jobs:
    - name: refuse partially staged files
      run: scripts/refuse-partially-staged.sh
    - name: lint
      glob: "*.{js,ts,cjs,mjs,jsx,tsx}"
      run: node scripts/lint-ratchet.ts --fix {staged_files}
      stage_fixed: true
    - name: format
      glob: "*.{js,ts,cjs,mjs,jsx,tsx,json,jsonc,css,md}"
      run: scripts/quiet.sh node_modules/.bin/biome format --write --reporter=concise --no-errors-on-unmatched --files-ignore-unknown=true {staged_files}
      stage_fixed: true
    - group:
        parallel: true
        jobs:
          - name: types
            run: node_modules/.bin/tsc --noEmit --incremental
          - name: seams
            run: scripts/quiet.sh node_modules/.bin/depcruise app packages/handler-example scripts --cache node_modules/.cache/depcruise && scripts/quiet.sh node_modules/.bin/depcruise packages/e2e/app --config packages/e2e/.dependency-cruiser.mjs --cache node_modules/.cache/depcruise-e2e
```

The `types` job is the odd one out: it is the only typecheck in the file, and
it runs in the parallel group with `seams`, after the lint and format jobs.

**The canonical modern hook is `course-video-manager/.husky/pre-commit`:** one
lint-staged call, then a list of cheap single-purpose check scripts.

```bash
pnpm exec lint-staged --concurrent false
pnpm run check:effect-tsc
pnpm run typecheck
pnpm run lint:boundaries
pnpm run check:file-tokens
pnpm run check:no-gitlinks
pnpm run check:db-clients
pnpm run check:env-example
pnpm run check:effect-guards
pnpm run check:frontend-state
pnpm run check:background-jobs
pnpm run check:complexity
```

Note `--concurrent false`: the checks run one after another.

**The 5k-token cap is real, and it has two proven implementations.** It is not
in `mattpocock/skills`; it is in his application repos.

`cookout` enforces it as a lint rule. `.oxlintrc.json`:

```json
"local/max-file-tokens": [
  "error",
  {
    "max": 5000
  }
],
```

and `lint/rules/max-file-tokens.js`:

```js
const CHARS_PER_TOKEN = 4;

const tokens = Math.ceil(context.sourceCode.text.length / CHARS_PER_TOKEN);
if (tokens > max) {
  context.report({ data: { max, tokens }, messageId: "tooLong", node: program });
}
```

with the message `"About {{tokens}} tokens, over the {{max}}-token budget.
Split the file along a seam."`. The rule is a `suggestion` by default and
promoted to `error` in the config, so it fails the lint.

`course-video-manager` enforces it with a shell script,
`scripts/check-file-tokens.sh`:

```bash
file_list() {
  if [ "${1:-}" = "--all" ]; then
    git ls-files
  else
    git diff --cached --name-only --diff-filter=d
  fi
}

MAX_TOKENS=5500
```

Staged files by default, every tracked file with `--all` for CI. The two
implementations differ in more than the number. `cookout` counts characters
(`context.sourceCode.text.length`); `course-video-manager` counts bytes
(`bytes=$(wc -c < "$file")`, then `tokens=$((bytes / 4))`). On a CJK file that
is a three-fold difference in the threshold, so a guard written against one of
them will not match the other.

`course-video-manager` also carries an `EXCLUDE_PATTERNS` list, and **each
exclusion carries a written justification in a comment** - why the file cannot
be split, who owns it, that the list only shrinks. `cookout`'s config has a
global `ignorePatterns` list instead, with no justifications:

```json
"ignorePatterns": [
  "lint/canary/**",
  "lint/fixers/**",
  "lint/fixers-run/**",
  "app/modules/sdk/lib/generated/**",
  "coverage/**"
],
```

Copy that habit, not just the number.

**The pre-commit time budget is 2 seconds.** `cookout/scripts/lib/budgets.ts`:

```js
const PRE_COMMIT_SECONDS = 2;
```

**Partial staging is refused, not tolerated.** `cookout/scripts/refuse-partially-staged.sh`
compares the unstaged and staged file lists and fails when a file is in both,
because a formatter over a partially staged file judges text that is not what
gets committed. `sandcastle` has its own `check-no-partially-staged.mjs` for
the same reason, and uses `lint-staged --no-stash` because `refs/stash` is
shared across worktrees.

**A commit that stages nothing fails loudly.** `cookout/scripts/commit.sh`
wraps `git commit` and fails first, because lefthook skips every job when
nothing is staged, so the hook would silently pass.

**There is no pre-push hook.** Across `mattpocock/skills`, `sandcastle`,
`cookout`, `course-video-manager` and `dictionary-of-ai-coding`, a recursive
listing of the repository tree returns no pre-push hook file at all:
`skills` has none, `sandcastle` has `.husky/pre-commit` only, `cookout` has
`lefthook.yml` only, `course-video-manager` and `dictionary-of-ai-coding` have
`.husky/pre-commit` only. A code search over every repo the account owns
finds one path containing `pre-push`:
`mattpocock/ai-hero-cli/.beads/hooks/pre-push`, machine-generated by a
third-party issue tracker, and not a lint or test gate.

**What a git hook cannot do, Matt does in the agent layer instead.** Three
verified examples:

- `course-video-manager` has a Claude Code `PreToolUse` hook on `Bash`
  (`.claude/hooks/block-npx-tsc.sh`) that exits 2 to block `npx tsc` and
  print "Use `pnpm run typecheck` instead of `npx tsc`". It reads the hook
  payload from stdin and only fires when `npx` is the first word of the
  command, so a commit message that merely mentions `npx tsc` is not
  blocked.
- `sandcastle`'s `.claude/settings.json` allowlists `git add:*` and
  `git commit:*` but not `git push:*`. The push is not blocked by a hook; it
  is simply not permitted.
- The prompt carries the rule: "Do not close the sub-issue yourself. Do not
  push the branch. The workflow handles both."

Note the collision with Anthropic's advice: `course-video-manager` has
exactly the `PreToolUse` hook on `Bash` that Anthropic says stops the
`/ship` watch from running. Matt accepts losing the watch in that repo to
keep the guardrail.

**CI does not re-run what the hook ran - in one repo.** `cookout/AGENTS.md`
says so explicitly: "It doesn't run lint, format, types or seams, since the
pre-commit hook ran them on every commit." `sandcastle` does the opposite.
Its hook is `check-no-partially-staged.mjs` and `lint-staged --no-stash`, and
nothing else. Typecheck and tests live in
`.github/workflows/ci.yml` (`npm run typecheck`, `npm run build`,
`npm test`), and the agent workflow tells the agent to run them before
committing: "Before committing, run `npm run typecheck` and `npm run test` to
ensure the tests pass."

| Layer | mattpocock |
|---|---|
| pre-commit | lint-staged, then cheap single-purpose checks, then typecheck, all in one hook, budgeted at 2 seconds |
| pre-push | none, anywhere in the org |
| CI | `sandcastle` runs typecheck and tests there; `cookout` does not repeat what the hook ran |
| agent layer | prompt instructions; a Claude Code `PreToolUse` hook on `Bash` that blocks a wrong command; a `git push` that is not in the permission allowlist |

## Anthropic

The two posts are about the `/ship` watch and about verification.

**Git hooks do not cover the agent, so CI carries the gate.**

> "Furthermore, the commits and pushes made by Claude during the watch are not
> affected by git hooks in your repo, so make sure any checks that need to be
> present are added to CI and branch rules."

**The watch's own commits deliberately leave out the files that set the rules.**

> "The watch's own commits also leave out the files that set the rules:
> `.github/`, `CODEOWNERS`, `CLAUDE.md`, `.claude/`, git hooks, etc."

**The cheap checks run first, and the agent runs them before the PR.**

> "The team also runs cheap checks first... On our team, Claude runs the tests,
> build, and linter before opening a pull request. You can enforce this with a
> hook that runs the tests when Claude finishes, or a /goal of a passing test
> suite."

**A commit gate blocks a commit the session did not verify.** Modes are `off`,
`observe` and `enforce`.

> "Observe mode will log what would have been blocked, so that we can review
> any false positives and ensure no one is impacted."

> "Enforce mode will block the commit. Any commit can carry an explanation in
> its message as to why it didn't get verified. If commits have been blocked
> twice in the session, the next one will be allowed through so Claude doesn't
> get stuck - Claude Code isn't perfect."

**A `verify` skill is the thing that makes the gate honest.**

> "To codify how to start the simulator or run your app, create a skill called
> verify. Put it in a .claude/skills/ folder in your repo, as close to the
> relevant code as you can... Claude knows to use the verify skill before
> committing changes."

**One trap:** a `PreToolUse` or `PermissionRequest` hook on `Bash` in the
repo's `.claude/settings.json` stops the watch from running at all. The watch
is the part of `/ship` that watches a PR, and it also runs on its own as
`/steward`.

| Layer | Anthropic |
|---|---|
| pre-commit | not relied on for agent commits |
| pre-push | not relied on for agent commits |
| CI + branch rules | the real gate; every check must live here too |
| agent layer | tests, build and linter before the PR; a `verify` skill; a commit gate in `off` / `observe` / `enforce` |

## pstack

**There are no git hooks in pstack.** The repo root has no `.husky/`, no
`.pre-commit-config.yaml`, no `lefthook.yml` and no `.github/` directory at
all. `setup-pstack` is a model-configuration skill: for Claude Code it writes
`~/.claude/rules/pstack-models.md`, an always-applied rule, and it has nothing
to do with git.

The contribution is doctrinal, and it is about *how to decide* what goes in a
hook:

> "keep a table in the agent instruction file that pairs each rule with what
> enforces it"

> "If the fix is structural, only use the structural fix. The instruction is
> the symptom."

> "Prove each new check fails on a real past mistake. Run the same command
> locally and in CI."

> "Each commit lands on its own."

> "Verify every output by checking the real thing directly... Proxies (file
> mtimes, self-reports, cached output, 'it compiles') do not count."

> "Green CI and an approving bot review are not verdicts, because neither runs
> the change as a user would."

| Layer | pstack |
|---|---|
| pre-commit | none |
| pre-push | none |
| CI | the same command that runs locally |
| agent layer | a rule-to-enforcer table; each check must fail on a real past mistake |

## Where they agree, and where they do not

| Question | mattpocock | Anthropic | pstack |
|---|---|---|---|
| Is a hook a gate? | no | no, explicitly | no |
| Is there a pre-push hook? | no, none anywhere | no, not relied on | no |
| Where do the slow checks run? | in the hook, budgeted at 2 seconds | CI and branch rules | the same command locally and in CI |
| Does CI re-run what the hook ran? | no in `cookout`, yes in `sandcastle` | yes, always | yes, always |
| Where do the rules live? | the hook file | agent file plus CI | a rule/enforcer table in the agent file |
| What is the newest check's first mode? | not stated | observe, then enforce | prove it fails on a real past mistake |
| Per-file token or size limit? | yes: 5000 in `cookout`, 5500 in `course-video-manager` | none | none |

The row that matters most is **"does CI re-run what the hook ran"**. Anthropic
and pstack say yes, for a reason: an agent's commit may skip the hook, so a
check that exists only in the hook is a check that runs on one machine and
nowhere else. `cookout` says no, on the grounds that the hook ran on every
commit. Both are defensible, and they are answering different questions - a
human-only team can trust the hook, an agent-driven team cannot.

## The synthesis this skill uses

| Layer | Runs | Budget | Holds | Enforced by |
|---|---|---|---|---|
| `pre-commit` | every commit, staged files only | under 2 seconds | refuse partial staging, format, lint, secret scan, token cap | the hook |
| `pre-push` | every push | under 2 minutes | typecheck, unit tests | the hook |
| CI | every push to the server | minutes | build, full test suite, e2e, the same checks | branch rules |

The typecheck sits in `pre-push`, with one exception: an incremental typecheck
that measurably fits inside the 2-second budget may stay in `pre-commit`, the
way `mattpocock/cookout` does it. Say which you chose, and why.

What that table takes from where:

- **mattpocock:** the staged-files-only pre-commit, the cheap
  single-purpose-check list, the 2-second budget, the partial-staging guard,
  and the 5000-token cap, and the habit of writing down why a file is
  excluded from a check.
- **Anthropic:** CI carries every check, because the agent's commits skip the
  hook.
- **pstack:** the rule-to-enforcer table, and the rule that a check has to
  fail on a real past mistake before it is allowed to block.

**One deliberate addition.** The `pre-push` layer is this skill's own, not
Matt's - he has no hand-written pre-push hook in any of his repos. It exists
because a 2-second pre-commit budget has nowhere to put a typecheck, and a
typecheck that does not fit in 2 seconds still has to run somewhere before a
push lands. Putting it in `pre-push` keeps it out of `pre-commit`, where it
would train `--no-verify`.

**One inherited correction.** `cookout` runs typecheck inside the pre-commit
hook: `tsc --noEmit --incremental`, in the parallel group beside the `seams`
job. That is a defensible choice in a repo with an incremental typechecker and
a 2-second budget. This skill moves the typecheck to `pre-push` by default,
because the budget is a guide, not a law, and a typecheck that takes 8
seconds is the difference between a hook people keep and a hook people bypass.
