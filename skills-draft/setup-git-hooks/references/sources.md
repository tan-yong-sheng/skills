# Sources

Every quote used in this skill, with where it came from and the commit it was
read at. All pins are full 40-character SHAs.

## Anthropic (claude.dev)

claude.dev is Anthropic's developer blog. The Claude Code product documentation
is a different site, at `code.claude.com/docs`.

### "The work after you open a PR"

<https://claude.dev/blog/the-work-after-you-open-a-pr/>

> "Furthermore, the commits and pushes made by Claude during the watch are not
> affected by git hooks in your repo, so make sure any checks that need to be
> present are added to CI and branch rules."

> "The watch's own commits also leave out the files that set the rules:
> `.github/`, `CODEOWNERS`, `CLAUDE.md`, `.claude/`, git hooks, etc."

> "For example, you can't run a watch if you have a `PreToolUse` or
> `PermissionRequest` hook on Bash in the `.claude/settings.json` of your repo."

> "The team also runs cheap checks first... On our team, Claude runs the tests,
> build, and linter before opening a pull request. You can enforce this with a
> hook that runs the tests when Claude finishes, or a /goal of a passing test
> suite."

### "How the Claude Code team thinks about verification"

<https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/>

> "We've also created a commit gate that can block a commit if the session did
> not contain /code-review or /verify. We've set it up with off, observe, and
> enforce modes."

> "Observe mode will log what would have been blocked, so that we can review
> any false positives and ensure no one is impacted."

> "Enforce mode will block the commit. Any commit can carry an explanation in
> its message as to why it didn't get verified. If commits have been blocked
> twice in the session, the next one will be allowed through so Claude doesn't
> get stuck - Claude Code isn't perfect."

> "To codify how to start the simulator or run your app, create a skill called
> verify. Put it in a .claude/skills/ folder in your repo, as close to the
> relevant code as you can... Claude knows to use the verify skill before
> committing changes."

Steward rule example from the same series:

> "- Run npm test and npm run lint before pushing a fix."

Blog posts are not versioned by commit, so these entries are recorded as plain
URLs. They are reported as `unpinned` by `bun run check:upstream`, and that is
correct: there is no upstream commit for a blog post.

## mattpocock

Repository: <https://github.com/mattpocock/skills>

| Path | SHA | Date | What was read |
|---|---|---|---|
| `skills/misc/setup-pre-commit/SKILL.md` | `321658273cb1d20b76026717d027d505790106d4` | 2026-08-19 | the skill itself, at its last commit before deletion |
| `.changeset/remove-setup-pre-commit.md` | `1320975ca8826bf14b81e57e8368199f49b639f0` | 2026-12-14 | why it was removed |

The skill file does not exist at `1320975ca8826bf14b81e57e8368199f49b639f0`
- that commit deleted it. `321658273cb1d20b76026717d027d505790106d4` is its
last surviving commit, so that is the pin.

The removal changeset says, in full:

> "Remove the **`setup-pre-commit`** skill. It sat frozen in `misc/`, and its
> last step staged and committed every changed file, sweeping unrelated
> work-in-progress into the commit. Thanks @kashman001 for reporting it
> ([#1597](https://github.com/mattpocock/skills/issues/1597)). Nothing replaces
> it. Ask your agent to set up Husky and lint-staged directly, or keep your
> installed copy."

### sandcastle

Repository: <https://github.com/mattpocock/sandcastle>

| Path | SHA | Date | What was read |
|---|---|---|---|
| `.husky/pre-commit` | `caf7ecdd5ddcf8f859f8fa6ee4d734651550efb6` | 2026-10-31 | the live hook: `check-no-partially-staged.mjs` and `npx lint-staged --no-stash` |
| `scripts/check-no-partially-staged.mjs` | `a7b46593c77f08eeba73a653b23c610ebc03feae` | 2026-11-03 | the partial-staging guard the hook calls |
| `.sandcastle/implement-prompt.md` | `c86f0518841fdf7fb71d9e7126abc6978db2eda9` | 2026-10-20 | where typecheck and test are run: by the agent, before committing |
| `.github/workflows/ci.yml` | `661cc60e286abdf6a64a3b2ed2c4fb9dfb537e55` | 2026-12-28 | CI runs `npm run typecheck`, `npm run build`, `npm test` |
| `.claude/settings.json` | `356e486d4fcebaaf57464b4a27c9c232ff1c9733` | 2026-10-31 | the permission allowlist: `git add:*` and `git commit:*`, but no `git push:*` |

### cookout

Repository: <https://github.com/mattpocock/cookout>

| Path | SHA | Date | What was read |
|---|---|---|---|
| `lefthook.yml` | `6c6d697aceb38365b971adbb425c4a1a77f250eb` | 2026-12-17 | the pre-commit job list and `stage_fixed: true` |
| `.oxlintrc.json` | `f708d83fa29fafaeacefa0445401103885e530a5` | 2026-12-13 | `"local/max-file-tokens": ["error", { "max": 5000 }]`, and the global `ignorePatterns` list |
| `lint/rules/max-file-tokens.js` | `b3d93411000012b03d6faa401c517d4edc7f60bb` | 2026-11-22 | the 5000-token rule, `CHARS_PER_TOKEN = 4` |
| `scripts/refuse-partially-staged.sh` | `6e0e14202cf64d546992ff4696d0fd5a06522493` | 2026-11-22 | the partial-staging guard |
| `scripts/lint-ratchet.ts` | `cd41d3641aa12f4764b7adfae45811c94dd5ba20` | 2026-11-23 | the lint job: only files already on the ratchet fail |
| `scripts/commit.sh` | `68ad4fa37540b9309e1ac962ee8e3cf96505d616` | 2026-11-26 | the wrapper that fails when the commit stages nothing |
| `scripts/lib/budgets.ts` | `73b46bfdf75d8918d5be5fad96ea354d6a26852c` | 2026-11-25 | `PRE_COMMIT_SECONDS = 2` |
| `AGENTS.md` | `d323f2ab5d36d283ff77e19214fe26cf3e19bc28` | 2026-12-27 | CI does not repeat what the hook ran |

The rule's message, verbatim:

> "About {{tokens}} tokens, over the {{max}}-token budget. Split the file along
> a seam."

The `AGENTS.md` line, verbatim:

> "It doesn't run lint, format, types or seams, since the pre-commit hook ran
> them on every commit."

### course-video-manager

Repository: <https://github.com/mattpocock/course-video-manager>

| Path | SHA | Date | What was read |
|---|---|---|---|
| `scripts/check-file-tokens.sh` | `fbc90f1afca970b41493b1c1d928ee7333a5c4df` | 2026-11-22 | `MAX_TOKENS=5500`, staged-by-default file list, justified exclusions; it counts BYTES |
| `.husky/pre-commit` | `fe6fba487ce66b29edebfc15b4093852e29a59dc` | 2026-11-22 | the canonical modern hook: one lint-staged call, then the check scripts |
| `.claude/hooks/block-npx-tsc.sh` | `ba476c6f69b65e9bd63ad035095d0f9767209e16` | 2026-07-16 | the `PreToolUse` Bash hook that blocks `npx tsc` |
| `.claude/settings.json` | `a8463173f8ec87f3f3f5a194b9e5109debe23051` | 2026-10-07 | registers that hook |
| `.sandcastle/implement-prd/prompt.md` | `efe995bdf40b78212a52e3bdec3323fa61dac701` | 2026-12-17 | "Do not close the sub-issue yourself. Do not push the branch." |

### ai-hero-cli

Repository: <https://github.com/mattpocock/ai-hero-cli>

| Path | SHA | Date | What was read |
|---|---|---|---|
| `.beads/hooks/pre-push` | `db0bc6317a3b3d291ee555523a2baf2d1061c7b5` | 2026-04-15 | the only `pre-push` path in the account, and it is machine-generated |

The file is 781 bytes and says so itself:

> "--- BEGIN BEADS INTEGRATION v1.0.0 --- This section is managed by beads.
> Do not remove these markers."

All it does is call `bd hooks run pre-push`, the issue tracker. It is not a
lint or test gate, so it is not evidence of a push-time check.

### The two token checks do not count the same thing

Neither is a real tokenizer, and they disagree on anything that is not ASCII.

- `cookout` counts CHARACTERS: `context.sourceCode.text.length / 4`. JavaScript
  `.length` counts UTF-16 code units, so an emoji counts as two.
- `course-video-manager` counts BYTES: `wc -c`, then `bytes / 4`. A CJK
  character is three UTF-8 bytes, so it counts as three.

For ASCII text the two agree exactly. For CJK the byte count reads about three
times too high. For emoji the byte count reads four times the character count,
and the two character counts still differ by two, because the script shipped
with this skill counts Unicode code points while `cookout` counts UTF-16 code
units. Expect a slightly lower number than `cookout` on a file with emoji.

## pstack

Repository: <https://github.com/backnotprop/pstack>

| Path | SHA | Date | What was read |
|---|---|---|---|
| `skills/poteto-mode/SKILL.md` | `e040eac3d551e894f028b5a2a45b9d5c05f4f7e6` | 2026-12-19 | the workflow doctrine |
| `skills/setup-pstack/SKILL.md` | `177a8c0776f8b6cfccbef38808535e0141149e13` | 2026-12-18 | confirmed to be model configuration, not git hooks |

Quoted doctrine:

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

## Hook runner documentation

The runner facts in `tooling.md` come from each project's own source.

| Path | SHA | Date | What was read |
|---|---|---|---|
| `typicode/husky` `husky` | `7d296330289b5c6e2feb1940efc3f218b3808e07` | 2024-07-26 | the wrapper: `sh -e`, and the `PATH` it sets |
| `typicode/husky` `docs/troubleshoot.md` | `f6cc4108837863bfbd31a861fdd8422637a492b1` | 2024-07-19 | hook names, uninstall, `core.hooksPath` |
| `pre-commit/pre-commit` `pre_commit/commands/install_uninstall.py` | `1c439b5a79d1c6ff9e36327f852e58e79452124c` | 2023-07-01 | the refusal when `core.hooksPath` is set |
| `evilmartians/lefthook` `internal/command/install.go` | `b19dce6586f9011f881b550c1fc8ecee79c2c76d` | 2026-12-16 | the same refusal, and the two ways out of it |
| `lint-staged/lint-staged` `README.md` | `f28b2b6200dd88074422915b0d5030e1db1cdeef` | 2026-09-23 | the `ACMR` file filter, and the hidden unstaged hunks |

The Claude Code product documentation is a different site from the claude.dev
blog. From <https://code.claude.com/docs/en/ship-command>:

> "During a watch, when Claude acts without a message from you, it writes its
> git fetches, merges, commits, and pushes in the form
> `git -c core.hooksPath=/dev/null push`."

That is the mechanism behind the blog's claim that a watch's commits are not
covered by the repo's hooks. The same page's reference table says the repo's
git hooks "run" for the commit and push Claude Code runs itself, and only the
watch turns skip them - so the collision is narrower than "agent commits skip
hooks".

Not used, because it could not be verified: `hook.<name>.command`, and the
`SHELL_PATH` environment variable git uses to run hooks.

## What was searched and came back empty

These were checked directly, and the negative result is part of the finding:

- **A git hook of any kind in `backnotprop/pstack`.** No `.husky/`, no
  `.pre-commit-config.yaml`, no `lefthook.yml`, no CI workflow directory.
- **A live `setup-pre-commit` skill in `mattpocock/skills`.** It was deleted on
  2026-12-14. It must not be cited as a current upstream skill.
- **A `pre-push` hook anywhere in the `mattpocock` org.** A recursive grep for
  `pre-push` across `mattpocock/skills`, `sandcastle`, `cookout`,
  `course-video-manager` and `dictionary-of-ai-coding` returns nothing. The one
  hit in the whole org is `mattpocock/ai-hero-cli/.beads/hooks/pre-push`, which
  is generated by a third-party issue tracker and is not a check.

An absence cannot be pinned to a file, so it is pinned to the tree that was
listed. Each row is the commit whose full recursive tree was read:

| Repository | SHA of the listed tree | Hook files in it |
|---|---|---|
| `mattpocock/skills` | `a4351dd7ce7ab86cc94a183efb05abaccbae2470` | none |
| `mattpocock/sandcastle` | `07e7d9626187d0c9deb73b7ad4a053057716d583` | `.husky/pre-commit` only |
| `mattpocock/cookout` | `6bb7787c8cfc69a4830d35ff65251af29df3bedb` | `lefthook.yml` only |
| `mattpocock/course-video-manager` | `132287c0bf782c4438088cf0d94427a12b83e05a` | `.husky/pre-commit` only |
| `mattpocock/dictionary-of-ai-coding` | `8a56b8ae80dd184f83a958e898516bff52653633` | `.husky/pre-commit` only |
| `mattpocock/ai-hero-cli` | `2978c525c8ee17e26f45304e64e656af15f36dd4` | `.beads/hooks/{pre-commit,pre-push,post-merge,post-checkout,prepare-commit-msg}` |

## Git's own documentation

Two pages from git-scm.com. They are not versioned by commit, so they stay
unpinned, but they are the authority for the hook contract in `tooling.md`.

<https://git-scm.com/docs/githooks>

- `pre-commit` "takes no parameters".
- `commit-msg` "is given two parameters: the name of the file that holds the
  proposed commit log message, and the name of the commit message".
- `pre-push` "takes two parameters, the name of the remote and the location of
  the remote", and the refs to be pushed arrive on standard input, one per
  line, as `<local ref> SP <local object name> SP <remote ref> SP <remote
  object name> LF`.
- "If the hook exits with a non-zero status, the push is aborted" - and the
  same for `pre-commit`, where a non-zero exit aborts the commit.

<https://git-scm.com/book/en/v2/Customizing-Git-Git-Hooks>

> "It's important to note that client-side hooks are not copied when you clone
> a repository. If your intent with these scripts is to enforce a policy,
> you'll probably want to do that on the server side."

That is why every check in a hook needs a twin in CI.

## On the 5000-token number

The request that produced this skill asked for "a 5k-token limit per file".
The number is not invented here: it is the exact limit in `cookout`'s oxlint
rule (`"max": 5000`), and `course-video-manager` ships the same idea as a
shell check at 5500. What this skill adds is the packaging - a guard script
that a target repo can copy in, and the rule that every exclusion carries a
written justification.
