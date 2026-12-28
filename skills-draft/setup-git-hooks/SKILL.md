---
name: setup-git-hooks
description: Set up git pre-commit and pre-push hooks for a codebase. Picks a hook runner, puts the fast staged-file checks in pre-commit and the slower typecheck and tests in pre-push, adds a per-file token cap, and keeps CI as the real gate. Use when the user wants to add git hooks, set up Husky, configure lint-staged, add commit-time formatting, typechecking or testing, or block a push.
metadata:
  version: 0.1.1
  created: "2026-12-28"
  updated: "2026-12-28"
  credits:
    skill: setup-pre-commit
    author: mattpocock
    url: "https://github.com/mattpocock/skills/blob/321658273cb1d20b76026717d027d505790106d4/skills/misc/setup-pre-commit/SKILL.md"
    sha: "321658273cb1d20b76026717d027d505790106d4"
    synced: "2026-12-28"
    role: reference
  sources:
    - url: "https://github.com/mattpocock/skills/blob/1320975ca8826bf14b81e57e8368199f49b639f0/.changeset/remove-setup-pre-commit.md"
      sha: "1320975ca8826bf14b81e57e8368199f49b639f0"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/sandcastle/blob/caf7ecdd5ddcf8f859f8fa6ee4d734651550efb6/.husky/pre-commit"
      sha: "caf7ecdd5ddcf8f859f8fa6ee4d734651550efb6"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/sandcastle/blob/c86f0518841fdf7fb71d9e7126abc6978db2eda9/.sandcastle/implement-prompt.md"
      sha: "c86f0518841fdf7fb71d9e7126abc6978db2eda9"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/sandcastle/blob/661cc60e286abdf6a64a3b2ed2c4fb9dfb537e55/.github/workflows/ci.yml"
      sha: "661cc60e286abdf6a64a3b2ed2c4fb9dfb537e55"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/sandcastle/blob/356e486d4fcebaaf57464b4a27c9c232ff1c9733/.claude/settings.json"
      sha: "356e486d4fcebaaf57464b4a27c9c232ff1c9733"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/course-video-manager/blob/ba476c6f69b65e9bd63ad035095d0f9767209e16/.claude/hooks/block-npx-tsc.sh"
      sha: "ba476c6f69b65e9bd63ad035095d0f9767209e16"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/course-video-manager/blob/a8463173f8ec87f3f3f5a194b9e5109debe23051/.claude/settings.json"
      sha: "a8463173f8ec87f3f3f5a194b9e5109debe23051"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/course-video-manager/blob/efe995bdf40b78212a52e3bdec3323fa61dac701/.sandcastle/implement-prd/prompt.md"
      sha: "efe995bdf40b78212a52e3bdec3323fa61dac701"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/cookout/blob/f708d83fa29fafaeacefa0445401103885e530a5/.oxlintrc.json"
      sha: "f708d83fa29fafaeacefa0445401103885e530a5"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/cookout/blob/b3d93411000012b03d6faa401c517d4edc7f60bb/lint/rules/max-file-tokens.js"
      sha: "b3d93411000012b03d6faa401c517d4edc7f60bb"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/cookout/blob/6c6d697aceb38365b971adbb425c4a1a77f250eb/lefthook.yml"
      sha: "6c6d697aceb38365b971adbb425c4a1a77f250eb"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/cookout/blob/6e0e14202cf64d546992ff4696d0fd5a06522493/scripts/refuse-partially-staged.sh"
      sha: "6e0e14202cf64d546992ff4696d0fd5a06522493"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/cookout/blob/73b46bfdf75d8918d5be5fad96ea354d6a26852c/scripts/lib/budgets.ts"
      sha: "73b46bfdf75d8918d5be5fad96ea354d6a26852c"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/cookout/blob/d323f2ab5d36d283ff77e19214fe26cf3e19bc28/AGENTS.md"
      sha: "d323f2ab5d36d283ff77e19214fe26cf3e19bc28"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/course-video-manager/blob/fbc90f1afca970b41493b1c1d928ee7333a5c4df/scripts/check-file-tokens.sh"
      sha: "fbc90f1afca970b41493b1c1d928ee7333a5c4df"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/backnotprop/pstack/blob/e040eac3d551e894f028b5a2a45b9d5c05f4f7e6/skills/poteto-mode/SKILL.md"
      sha: "e040eac3d551e894f028b5a2a45b9d5c05f4f7e6"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/typicode/husky/blob/7d296330289b5c6e2feb1940efc3f218b3808e07/husky"
      sha: "7d296330289b5c6e2feb1940efc3f218b3808e07"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/typicode/husky/blob/f6cc4108837863bfbd31a861fdd8422637a492b1/docs/troubleshoot.md"
      sha: "f6cc4108837863bfbd31a861fdd8422637a492b1"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/pre-commit/pre-commit/blob/1c439b5a79d1c6ff9e36327f852e58e79452124c/pre_commit/commands/install_uninstall.py"
      sha: "1c439b5a79d1c6ff9e36327f852e58e79452124c"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/evilmartians/lefthook/blob/b19dce6586f9011f881b550c1fc8ecee79c2c76d/internal/command/install.go"
      sha: "b19dce6586f9011f881b550c1fc8ecee79c2c76d"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/lint-staged/lint-staged/blob/f28b2b6200dd88074422915b0d5030e1db1cdeef/README.md"
      sha: "f28b2b6200dd88074422915b0d5030e1db1cdeef"
      synced: "2026-12-28"
      role: reference
    - "https://claude.dev/blog/the-work-after-you-open-a-pr/"
    - "https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/"
    - "https://code.claude.com/docs/en/ship-command"
---

# Setup git hooks

A git hook is a speed bump. It catches a mistake in one second, on the machine
that made it. It is not a gate: `git commit --no-verify` skips it, and so does
Anthropic's `/ship` watch - during a watch Claude runs its own commits and
pushes as `git -c core.hooksPath=/dev/null push`, so the repo's hooks are
switched off for those turns. A plain `git commit` from an ordinary session
does run them.

Anthropic says it plainly:

> "Furthermore, the commits and pushes made by Claude during the watch are not
> affected by git hooks in your repo, so make sure any checks that need to be
> present are added to CI and branch rules."
> - <https://claude.dev/blog/the-work-after-you-open-a-pr/>

So this skill sets up three layers and says which one owns each check. The git
hooks are the fast local copy of what CI already runs. CI is the gate.

## The three layers

| Layer | Runs | Budget | Holds | Enforced by |
|---|---|---|---|---|
| `pre-commit` | every commit, staged files only | under 2 seconds | format, lint, secret scan, per-file token cap | the hook |
| `pre-push` | every push | under 2 minutes | typecheck, unit tests | the hook |
| CI | every push to the server | minutes | build, full test suite, e2e, the same checks | branch rules |

Two rules fall out of this table:

- **Never put a slow check in `pre-commit`.** A hook that takes 30 seconds
  trains people to reach for `--no-verify`, which turns off every other check
  with it. Two seconds is the budget `mattpocock/cookout` writes down
  (`PRE_COMMIT_SECONDS = 2` in `scripts/lib/budgets.ts`); treat it as the
  ceiling to aim under, not a target to fill.
- **Every check in a hook needs a twin in CI.** A hook-only check is a check
  that runs on one machine and nowhere else.

One layer here is this skill's own addition. mattpocock has **no pre-push hook
anywhere** - not in `skills`, `sandcastle`, `cookout` or `course-video-manager`.
The `pre-push` row exists because a 2-second pre-commit budget has nowhere to
put a typecheck, and a typecheck too slow for the hook still has to run before
a push lands.

## Steps

### 1. Read the repo before writing anything

Find out what already exists. Do not add a second hook runner to a repo that
has one.

```sh
ls package.json pnpm-lock.yaml yarn.lock bun.lockb Cargo.toml \
   pyproject.toml go.mod Makefile 2>/dev/null
git config core.hooksPath
ls -d .husky .githooks 2>/dev/null
ls lefthook.yml .pre-commit-config.yaml .lintstagedrc 2>/dev/null
ls .github/workflows 2>/dev/null
grep -A 20 '"scripts"' package.json 2>/dev/null
```

Note four things:

- the package manager, from the lockfile
- the existing `typecheck`, `lint`, `test` and `format` script names
- an existing hook runner, which wins over any default here
- what CI already runs, which is the list the hooks must mirror

### 2. Pick the hook runner

Use what the repo already has. If it has nothing, pick by stack:

| Repo | Runner | Why |
|---|---|---|
| Node or Bun | Husky v9 | hooks live in `.husky/` and are committed, so the whole team gets them |
| Mixed languages | lefthook | one binary, one YAML file, no per-language setup |
| Python | pre-commit | the ecosystem standard, and it manages its own environments |
| Anything else | plain `.githooks/` | no dependency, wired up with `core.hooksPath` |

`references/tooling.md` has the install commands and the gotchas for each.

Every runner below puts its hook files in a directory. Call it the **hook
directory** and use it throughout:

| Runner | Hook directory |
|---|---|
| Husky v9 | `.husky/` |
| plain git | `.githooks/` |
| lefthook | `lefthook.yml` at the repo root, not a directory |
| pre-commit, prek | they generate the hook file themselves |

### 3. Write `pre-commit`

Staged files only. The hook reads the list from git; it never scans the tree.

```sh
#!/usr/bin/env sh
# Staged files only. -z keeps names with spaces or newlines intact.
git diff --cached --name-only --diff-filter=ACMR -z |
  while IFS= read -r -d '' f; do
    [ -f "$f" ] || continue
    # format, lint and secret-scan "$f" here
  done
```

Five checks fit here, in this order:

0. **Refuse a partially staged file.** If a file is staged *and* has unstaged
   changes, a formatter judges text that is not what gets committed. Fail
   before anything else runs:

   ```sh
   partial=$(comm -12 <(git diff --name-only | sort) \
                       <(git diff --cached --name-only | sort))
   [ -z "$partial" ] || { echo "Partially staged: $partial" >&2; exit 1; }
   ```

   This is `mattpocock/cookout`'s `scripts/refuse-partially-staged.sh`,
   nearly verbatim.
1. **Format** the staged files, if the repo has a formatter.
2. **Lint** the staged files, if the repo has a linter.
3. **Scan** the staged files for secrets, if the repo has a scanner.
4. **Cap the file size**, with the guard script from this skill.

**Copy the guard script into the repo first.** It lives in this skill at
`scripts/file-size-guard.sh`; it is not part of the target repo yet:

```sh
cp <skill dir>/scripts/file-size-guard.sh .githooks/file-size-guard.sh
chmod +x .githooks/file-size-guard.sh
```

Use the repo's hook directory from the table above - `.husky/file-size-guard.sh`
under Husky, `.githooks/file-size-guard.sh` for plain git. Then call it from
the hook:

```sh
bash .githooks/file-size-guard.sh --limit 5000 --mode warn
```

Call it with `bash`, not `sh`: the script uses bash arrays and
`set -o pipefail`, so `sh` on a Debian-style system (dash) fails it with
"Illegal option -o pipefail". If the target repo's hook is a POSIX `sh`
script, call the guard the same way from inside it.

Left to itself, the guard with no file arguments checks the staged set. Pass
file names explicitly only when the hook has already narrowed them down.

The cap is a per-file estimate of about 5000 tokens, computed as bytes divided
by four. It is a heuristic, not a tokenizer, and it says so in its output. The
default is `warn`, not `block`: a new check starts in observe mode, and it
only starts blocking once you know its false-positive rate. Switch it to
`--mode block` once the warnings are clean.

The 5000 is not a number invented for this skill. `mattpocock/cookout`
enforces exactly that limit as an oxlint rule - `.oxlintrc.json` carries
`"local/max-file-tokens": ["error", { "max": 5000 }]` - and
`mattpocock/course-video-manager` ships the same idea as a shell check with
`MAX_TOKENS=5500`. Both exclude generated, lock, docs and schema files, and
both carry a written justification for every exclusion. Copy that habit, not
just the number: an exclusion nobody can explain is an exclusion that will
quietly let a real file grow.

### 4. Write `pre-push`

This is where the slow checks live.

```sh
#!/usr/bin/env sh
set -e
npm run typecheck
npm run test
```

Use the script names the repo actually has. If the repo has no typecheck
script, do not invent one; say so and move on.

Where the typecheck goes is a judgement call, and mattpocock's own repos
disagree with each other: `cookout` runs `types` inside the pre-commit hook,
in parallel with the other jobs, because its typechecker is incremental and
its budget is 2 seconds; `sandcastle` keeps typecheck and tests out of the
hook entirely and has the agent run them before committing
("Before committing, run `npm run typecheck` and `npm run test`", in
`.sandcastle/implement-prompt.md`). Put it in `pre-push` unless the repo's
typecheck is fast enough to fit the 2-second budget - and then say which
choice you made and why.

### 5. Keep the agent layer honest

An agent working in the repo does not always pass through the git hook. Two
things close that gap, and both are optional:

- A **`verify` skill** in `.claude/skills/verify/SKILL.md` that runs the app
  end to end. Anthropic's own guidance:

  > "To codify how to start the simulator or run your app, create a skill
  > called verify. Put it in a .claude/skills/ folder in your repo, as close to
  > the relevant code as you can... Claude knows to use the verify skill before
  > committing changes."
  > - <https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/>

- A **commit gate** that blocks a commit when the session did not run
  `/code-review` or `/verify`. Anthropic's modes are `off`, `observe` and
  `enforce`:

  > "Observe mode will log what would have been blocked, so that we can review
  > any false positives and ensure no one is impacted."
  > - <https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/>

  In `enforce` the commit is blocked, and the blocked commit can carry its
  reason in the message. Two blocks in a session and the third commit is let
  through, "so Claude doesn't get stuck - Claude Code isn't perfect".

Start the gate in `observe`. Do not add a `PreToolUse` or `PermissionRequest`
hook on `Bash` to the repo's `.claude/settings.json` unless asked:
Anthropic notes that "you can't run a watch if you have a `PreToolUse` or
`PermissionRequest` hook on Bash in the `.claude/settings.json` of your
repo", and the watch is the part of `/ship` that watches a PR - it also runs
on its own as `/steward`. The collision is specific to those two events on
`Bash`. A `Stop` hook, which is what Anthropic recommends for running the
tests when Claude finishes, keeps working during a watch.

The trade is real, and `mattpocock/course-video-manager` makes it: that repo
has exactly the `PreToolUse` hook on `Bash` Anthropic warns about (it blocks
`npx tsc` and prints "Use `pnpm run typecheck` instead of `npx tsc`"), so
the watch does not run there. Ask which the repo wants before adding it.

### 6. Make CI the backstop

Add the same commands to the CI workflow, so the checks run on the server for
every push, including the ones that skipped the hook. A hook that is not in
CI is a suggestion.

### 7. Verify it, do not assume it

A hook that has never fired is not a hook.

```sh
echo test > hook-probe.txt
git add hook-probe.txt
git commit -m "probe"      # the hook must run, and must fail the commit
```

Then check:

- [ ] `pre-commit` ran, and failed the commit when a check failed
- [ ] `pre-push` ran, and failed the push when a check failed
- [ ] the same commands run in CI
- [ ] `git commit --no-verify` skips the hook, and that is written down

Delete the probe file and the probe commit.

## Rules

- **Never stage, never commit, never amend.** A hook reads and reports. The
  one time this was ignored, the skill that did it was deleted upstream:
  mattpocock's `setup-pre-commit` was removed because "its last step staged
  and committed every changed file, sweeping unrelated work-in-progress into
  the commit" (changeset `remove-setup-pre-commit.md` in
  <https://github.com/mattpocock/skills>). A hook that commits is not a hook.
- **Never touch unstaged files.** Every check runs against the staged set or
  the diff, never the working tree.
- **Never use `--no-verify` to get a commit through.** If a check is wrong,
  fix the check.
- **A new check starts in observe mode.** Ship it as a warning, count the
  false positives, then promote it to blocking.
- **Every rule needs an enforcer.** Write the table: rule, what enforces it,
  where it runs. A rule in an agent instruction file that nothing enforces is
  a rule that gets broken. pstack's wording:

  > "keep a table in the agent instruction file that pairs each rule with what
  > enforces it"
  > - <https://github.com/backnotprop/pstack>

- **Report the count.** Say how many files were checked. "Done" without a
  count is not evidence.

## References

- `references/tooling.md` - hook runners, install commands, and the gotchas
- `references/layers.md` - what each of the three published workflows puts in
  which layer, and where they disagree
- `references/sources.md` - every quote above, with its URL and pin
- `scripts/file-size-guard.sh` - the per-file token cap
