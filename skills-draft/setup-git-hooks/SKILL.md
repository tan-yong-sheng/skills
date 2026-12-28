---
name: setup-git-hooks
description: Set up git pre-commit and pre-push hooks for a codebase. Picks a hook runner, puts the fast staged-file checks in pre-commit and the slower typecheck and tests in pre-push, adds a per-file token cap, and keeps CI as the real gate. Use when the user wants to add git hooks, set up Husky, configure lint-staged, add commit-time formatting, typechecking or testing, or block a push.
metadata:
  version: 0.1.3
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
    - url: "https://github.com/mattpocock/sandcastle/blob/a7b46593c77f08eeba73a653b23c610ebc03feae/scripts/check-no-partially-staged.mjs"
      sha: "a7b46593c77f08eeba73a653b23c610ebc03feae"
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
    - url: "https://github.com/mattpocock/course-video-manager/blob/fe6fba487ce66b29edebfc15b4093852e29a59dc/.husky/pre-commit"
      sha: "fe6fba487ce66b29edebfc15b4093852e29a59dc"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/ai-hero-cli/blob/db0bc6317a3b3d291ee555523a2baf2d1061c7b5/.beads/hooks/pre-push"
      sha: "db0bc6317a3b3d291ee555523a2baf2d1061c7b5"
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
    - url: "https://github.com/mattpocock/cookout/blob/cd41d3641aa12f4764b7adfae45811c94dd5ba20/scripts/lint-ratchet.ts"
      sha: "cd41d3641aa12f4764b7adfae45811c94dd5ba20"
      synced: "2026-12-28"
      role: reference
    - url: "https://github.com/mattpocock/cookout/blob/68ad4fa37540b9309e1ac962ee8e3cf96505d616/scripts/commit.sh"
      sha: "68ad4fa37540b9309e1ac962ee8e3cf96505d616"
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
    - url: "https://github.com/backnotprop/pstack/blob/177a8c0776f8b6cfccbef38808535e0141149e13/skills/setup-pstack/SKILL.md"
      sha: "177a8c0776f8b6cfccbef38808535e0141149e13"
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
Anthropic's `/ship` watch, which pushes as `git -c core.hooksPath=/dev/null
push`. Anthropic says it plainly:

> "Furthermore, the commits and pushes made by Claude during the watch are not
> affected by git hooks in your repo, so make sure any checks that need to be
> present are added to CI and branch rules."
> - <https://claude.dev/blog/the-work-after-you-open-a-pr/>

So this skill sets up three layers and says which one owns each check. The git
hooks are the fast local copy of what CI already runs. CI is the gate.

## The three layers

| Layer | Runs | Budget | Holds | Enforced by |
|---|---|---|---|---|
| `pre-commit` | every commit, staged files only | under 2 seconds | refuse partial staging, format, lint, secret scan, token cap | the hook |
| `pre-push` | every push | under 2 minutes | typecheck, unit tests | the hook |
| CI | every push to the server | minutes | build, full test suite, e2e, the same checks | branch rules |

The typecheck sits in `pre-push`, with one exception: an incremental typecheck
that measurably fits inside the 2-second budget may stay in `pre-commit`, the
way `mattpocock/cookout` does it. Say which you chose, and why.

Two rules fall out of this table:

- **Never put a slow check in `pre-commit`.** A hook that takes 30 seconds
  trains people to reach for `--no-verify`, which turns off every other check
  with it. Two seconds is the budget `mattpocock/cookout` writes down
  (`PRE_COMMIT_SECONDS = 2`); aim under it, do not fill it.
- **Every check in a hook needs a twin in CI.** A hook-only check runs on one
  machine and nowhere else. Git's own book notes that client-side hooks are
  not copied on clone, so a policy that lives only in a hook is not a policy:
  <https://git-scm.com/book/en/v2/Customizing-Git-Git-Hooks>

One layer here is this skill's own addition. mattpocock has no hand-written
pre-push hook in `skills`, `sandcastle`, `cookout`, `course-video-manager` or
`dictionary-of-ai-coding`, and the one `pre-push` path in the account,
`ai-hero-cli/.beads/hooks/pre-push`, is machine-generated by a third-party
issue tracker. The row exists because a 2-second pre-commit budget has
nowhere to put a typecheck.

## Steps

### 1. Read the repo before writing anything

Find out what already exists. Do not add a second hook runner to a repo that
has one.

```sh
ls package.json pnpm-lock.yaml yarn.lock bun.lockb Cargo.toml pyproject.toml go.mod Makefile 2>/dev/null
git config core.hooksPath
ls -d .husky .githooks lefthook.yml .pre-commit-config.yaml .lintstagedrc .github/workflows 2>/dev/null
grep -A 20 '"scripts"' package.json 2>/dev/null
```

Note four things: the package manager, from the lockfile; the existing
`typecheck`, `lint`, `test` and `format` script names; an existing hook
runner, which wins over any default here; and what CI already runs, which is
the list the hooks must mirror.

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
#
# Husky v9 runs this with "sh -e" whatever the shebang says, and "sh" is dash
# on Debian: stay POSIX. Anything that needs bash goes in a script.
git diff --cached --name-only --diff-filter=ACMR -z |
  xargs -0 sh -c '
    for f do
      [ -f "$f" ] || continue
      # format, lint and secret-scan "$f" here
    done
  ' sh
```

Five checks fit here, in this order:

0. **Refuse a partially staged file.** If a file is staged *and* has unstaged
   changes, a formatter judges text that is not what gets committed. Fail
   before anything else runs. This needs bash, so it goes in a script,
   `scripts/refuse-partially-staged.sh`:

   ```bash
   #!/usr/bin/env bash
   set -euo pipefail
   partial=$(comm -12 <(git diff --name-only | sort) <(git diff --cached --name-only | sort))
   [ -z "$partial" ] || { echo "Partially staged: $partial" >&2; exit 1; }
   ```

   That is `mattpocock/cookout`'s `scripts/refuse-partially-staged.sh`. Call
   it with `bash`, not `sh`.
1. **Format** the staged files, if the repo has a formatter.
2. **Lint** the staged files, if the repo has a linter.
3. **Scan** the staged files for secrets, if the repo has a scanner.
4. **Cap the file size**, with the guard script from this skill.

**Copy the guard script into the repo first.** It lives in this skill at
`scripts/file-size-guard.sh`; it is not in the target repo yet. `SKILL_DIR` is
the directory this `SKILL.md` lives in, `HOOK_DIR` is the hook directory from
the table in step 2:

```sh
cp "$SKILL_DIR/scripts/file-size-guard.sh" "$HOOK_DIR/file-size-guard.sh"
chmod +x "$HOOK_DIR/file-size-guard.sh"
```

`HOOK_DIR` is `.husky` under Husky, `.githooks` for plain git. Call it from
the hook:

```sh
bash "$HOOK_DIR/file-size-guard.sh" --limit 5000 --mode warn
```

Call it with `bash`, not `sh`: the script uses bash arrays and
`set -o pipefail`, which dash rejects. A POSIX `sh` hook can call it the same
way.

Left to itself, the guard with no file arguments checks the staged set. Pass
file names only when the hook has already narrowed them down.

The cap is a per-file estimate of about 5000 tokens, computed as characters
divided by four - a heuristic, not a tokenizer. Characters, not bytes: a CJK
file is about three bytes per character, so counting bytes would trip the
limit at a third of the intended size. The default is `warn`, not `block`: a
new check starts in observe mode and blocks once its false-positive rate is
known.

The 5000 is not invented for this skill. `mattpocock/cookout` enforces
exactly that limit as an oxlint rule - `"local/max-file-tokens": ["error",
{ "max": 5000 }]` - and `mattpocock/course-video-manager` ships it as a
shell check with `MAX_TOKENS=5500`. The two count different things,
characters and bytes, and only the second writes a justification next to
every exclusion. Copy that habit: an exclusion nobody can explain quietly
lets a real file grow.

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

The typecheck goes in `pre-push`. mattpocock's repos disagree: `cookout`
runs `types` inside the pre-commit hook - `tsc --noEmit --incremental`, in
the parallel group beside the `seams` job - because its typechecker is
incremental and its budget is 2 seconds; `sandcastle` keeps typecheck and
tests out of the hook and has the agent run them before committing
("Before committing, run `npm run typecheck` and `npm run test`").

### 5. Keep the agent layer honest

An agent working in the repo does not always pass through the git hook. Two
things close that gap, and both are optional:

- A **`verify` skill** in `.claude/skills/verify/SKILL.md` that runs the app
  end to end, so the agent checks the real thing before committing.
  Anthropic's guidance: "create a skill called verify... Claude knows to use
  the verify skill before committing changes."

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
hook on `Bash` to the repo's `.claude/settings.json` unless asked: Anthropic
notes that "you can't run a watch if you have a `PreToolUse` or
`PermissionRequest` hook on Bash in the `.claude/settings.json` of your
repo". The watch is the part of `/ship` that watches a PR, and it also runs
on its own as `/steward`. The collision is specific to those two events on
`Bash`. A `Stop` hook, which is what Anthropic recommends for running the
tests when Claude finishes, keeps working during a watch.

The trade is real, and `mattpocock/course-video-manager` makes it: that repo
has exactly the `PreToolUse` hook on `Bash` Anthropic warns about, so the
watch does not run there. Ask which the repo wants before adding it.

### 6. Make CI the backstop

Add the same commands to the CI workflow, so the checks run on the server for
every push, including the ones that skipped the hook. A hook that is not in
CI is a suggestion.

A CI checkout has nothing staged, so a staged-files check finds no files and
passes. The token cap has an `--all-tracked` mode for that: it walks every
tracked file instead of the staged set. Use it in CI, the staged mode in the
hook.

### 7. Verify it, do not assume it

A hook that has never fired is not a hook.

The probe has to fail on purpose, or it proves nothing. Make the
partial-staging guard fire: stage a file, then change it again so the staged
copy and the working copy differ.

Run the probe in a throwaway repo. A `git commit` in the real repo commits
every staged file when the checks pass, which is the one thing a hook must
never do.

```sh
probe=$(mktemp -d)
git init -q "$probe"
mkdir -p "$probe/.githooks" "$probe/scripts"
cp .githooks/pre-commit "$probe/.githooks/pre-commit"
cp scripts/refuse-partially-staged.sh "$probe/scripts/refuse-partially-staged.sh"
git -C "$probe" config core.hooksPath .githooks
printf 'one\n' > "$probe/probe.txt"
git -C "$probe" add probe.txt
printf 'two\n' > "$probe/probe.txt"
git -C "$probe" commit -m "probe"   # must fail: the hook refuses it
```

Fix the paths to your runner's layout: Husky puts the hook in `.husky/`,
lefthook and pre-commit generate it. The commit must fail. If it succeeds,
the guard is not working. Delete the throwaway directory when you are done.

Then check:

- [ ] `pre-commit` ran, and refused the probe commit
- [ ] `pre-push` ran, and refused a push when a check failed - break the
      typecheck script on purpose, push, and watch the push stop
- [ ] the same commands run in CI
- [ ] `git commit --no-verify` skips the hook, and that is written down

## Rules

- **Never stage, never commit, never amend.** A hook reads and reports.
  mattpocock's `setup-pre-commit` was deleted upstream because "its last step
  staged and committed every changed file, sweeping unrelated
  work-in-progress into the commit". A hook that commits is not a hook.
- **Never touch unstaged files.** Every check runs against the staged set or
  the diff, never the working tree.
- **Never use `--no-verify` to get a commit through.** If a check is wrong,
  fix the check.
- **A new check starts in observe mode.** Ship it as a warning, count the
  false positives, then promote it to blocking.
- **Every rule needs an enforcer.** Write the table: rule, what enforces it,
  where it runs. A rule in an agent instruction file that nothing enforces is
  a rule that gets broken. pstack's wording: "keep a table in the agent
  instruction file that pairs each rule with what enforces it"
  (`skills/poteto-mode/SKILL.md`).

- **Report the count.** Say how many files were checked. "Done" without a
  count is not evidence.

## References

- `references/tooling.md` - hook runners, install commands, gotchas
- `references/layers.md` - what each published workflow puts in which layer,
  and where they disagree
- `references/sources.md` - every quote above, with its URL and pin
- `scripts/file-size-guard.sh` - the per-file token cap
