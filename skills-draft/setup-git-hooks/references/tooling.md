# Hook runners

Every install command and config path below was read from the project's own
README or docs. If a runner is not listed, the plain-git section at the bottom
covers it.

| Runner | Install | Config | Registers hooks with |
|---|---|---|---|
| Husky v9 | `npm install --save-dev husky` | none needed | `.husky/pre-commit` |
| lint-staged | `npm install --save-dev lint-staged` | `package.json` key, or `.lintstagedrc` | not a runner - it runs inside a hook |
| lefthook | `npm install lefthook --save-dev` | `lefthook.yml` | `lefthook install` |
| pre-commit (Python) | `pip install pre-commit` | `.pre-commit-config.yaml` | `pre-commit install` |
| prek | `uv tool install prek` | `.pre-commit-config.yaml`, or `prek.toml` | `prek install` |
| plain git | none | `git config core.hooksPath .githooks` | `.githooks/pre-commit` |

**One key, one owner.** Husky, lefthook and pre-commit all manage
`core.hooksPath`, and two of them refuse to install if you have already set it
by hand. pre-commit says:

> "Cowardly refusing to install hooks with `core.hooksPath` set."

lefthook says "Custom hooks paths are not supported by default" and points at
`lefthook install --force` or `lefthook install --reset-hooks-path`. So pick
one owner of that key - Husky, lefthook, pre-commit, or plain git - and do not
set `core.hooksPath` by hand and then install a runner.

## What git gives a hook

`pre-commit` "takes no parameters". `commit-msg` takes the path to the file
holding the proposed commit message. `pre-push` "is called with two parameters
which provide the name and location of the destination remote", and the refs
about to be pushed arrive on standard input, one line each:

```
<local-ref> SP <local-object-name> SP <remote-ref> SP <remote-object-name> LF
```

So `git push origin master:foreign` produces a line like
`refs/heads/master 67890 refs/heads/foreign 12345`. If the remote ref does
not exist yet, the last field is the all-zeroes object name; if the ref is
being deleted, the first field is `delete`.

Exit status is the whole contract. A non-zero exit from `pre-commit` "causes
the `git commit` command to abort before creating a commit", and a non-zero
exit from `pre-push` means "`git push` will abort without pushing anything".

## Husky v9

```sh
npm install --save-dev husky
npx husky init
```

The docs say `husky init` "creates a `pre-commit` script in `.husky/` and
updates the `prepare` script in `package.json`."

- Hooks live in `.husky/`, named after the git hook: `.husky/pre-commit`,
  `.husky/pre-push`, `.husky/commit-msg`. The name must match exactly -
  `precommit` and `pre-commit.sh` are not valid names.
- Husky uses git's own `core.hooksPath` feature, so the hooks are committed and
  every clone gets them.
- Husky runs the hook as `sh -e "$s" "$@"` with `node_modules/.bin` prepended
  to `PATH`. `set -e` is therefore already on, and a bare `lint-staged`
  resolves. Under plain git you need both yourself.
- Because the runner is `sh`, not your shebang, a hook file must be POSIX
  `sh`. On a Debian-style system `sh` is dash, so `read -r -d ''` and
  `comm -12 <(...)` fail at commit time. Put anything that needs bash in a
  script and call it with `bash`.
- `HUSKY=2` turns on `set -x` in the runner, which traces the hook as it runs.
  That is the debugging switch.
- The v8 header `#!/usr/bin/env sh` followed by
  `. "$(dirname "$0")/_/husky.sh"` is deprecated; Husky prints "They WILL FAIL
  in v10.0.0" about it. A v9 hook is a bare command list.
- The `prepare` script it writes is what installs the hooks on every
  `npm install`. A fresh clone with no install has no hooks.
- `HUSKY=0` turns the hooks off. Set it in CI if the install there is noise.
- Husky no longer autoinstalls; run `husky init` once, and let `prepare` keep
  it working.
- Uninstalling Husky leaves `core.hooksPath` pointing at `.husky/`, so
  `.git/hooks/` stays ignored. `git config --unset core.hooksPath` puts it
  back.
- A hook file can be a bare command. This is the whole of mattpocock's live
  hook in `sandcastle`:

```sh
npx lint-staged
```

## lint-staged

```sh
npm install --save-dev lint-staged
```

It is not a hook runner. It is what you call from inside a hook to run a
formatter or linter over the staged files only.

Config can live in:

- `package.json`, under the `"lint-staged"` key
- `package.yaml`
- `.lintstagedrc`, in JSON or YAML
- `.lintstagedrc.json`, `.lintstagedrc.yaml`, `.lintstagedrc.yml`
- `.lintstagedrc.mjs` or `lint-staged.config.mjs`
- `.lintstagedrc.cjs` or `lint-staged.config.cjs`
- `lint-staged.config.js` or `.lintstagedrc.js`
- a custom file, with `--config` or `-c`

The format is an object mapping a glob to a command:

```json
{ "*": "prettier --write" }
```

A value can be an array of commands to run in sequence; a nested array runs
them in parallel.

Two gotchas:

- **`--ignore-unknown` is a Prettier flag, not a lint-staged flag.** lint-staged
  "will always pass a list of all staged files to the task", so ignoring
  unknown file types is the task's job, which is why the flag appears inside
  the Prettier command and not on lint-staged.
- **lint-staged re-stages the files it fixed.** That is the point of a
  formatter hook, but it means a formatter hook does touch the index. A hook
  that sweeps in unrelated files is the failure mode, not the re-staging.
- **The default file filter is `ACMR`** - added, copied, modified, renamed. A
  deleted file is never handed to the task, so a secret scan or a token cap
  running inside lint-staged never sees the deletion. lint-staged also hides
  the unstaged hunks of a partially staged file while it runs, and puts them
  back afterwards.

## lefthook

```sh
npm install lefthook --save-dev
```

Config is `lefthook.yml` at the project root. `lefthook-local.yml` holds
per-developer overrides and is not committed.

```yaml
pre-commit:
  jobs:
    - name: lint
      run: yarn eslint {staged_files}

pre-push:
  parallel: true
```

`lefthook install` registers the hooks. `lefthook run <hook>` runs one hook by
hand, which is how you test it without making a commit. `lefthook.yml` is
re-read on every run, so editing it does not need a reinstall.

Keys used in the entries above: `jobs`, `name`, `run`, `files`, `glob`,
`exclude`, `root`, `script`, `runner`, `tags`, `exclude_tags`, `skip`, and a
top-level `output`.

`stage_fixed: true` on a job re-stages the files that job fixed. mattpocock's
`cookout` sets it on every formatting job, so the commit carries the
formatted content.

**lefthook skips every job when nothing is staged.** The hook then passes
without running anything. `mattpocock/cookout` wraps `git commit` in
`scripts/commit.sh` that fails loudly first, precisely because a silent pass
looks like a clean check.

## pre-commit (Python)

```sh
pip install pre-commit
pre-commit install --hook-type pre-commit --hook-type pre-push
```

`pre-commit install` on its own installs **only** the `pre-commit` hook. The
`pre-push` hook has to be named with `--hook-type`, or it goes in as
`default_install_hook_types` in `.pre-commit-config.yaml`:

```yaml
default_install_hook_types: [pre-commit, pre-push]
```

Config is `.pre-commit-config.yaml`.

To skip a hook for one commit, set `SKIP` to a comma-separated list of hook
ids: `SKIP=flake8 git commit -m "foo"`.

The first run builds an isolated environment per hook, which needs network
access. That is why it is a poor fit for a fast local `pre-commit` in most
repos - it is a good fit when you want a large, well-maintained hook
catalogue and do not mind the setup cost.

## prek

"A fast Git hook manager written in Rust." It is "fully compatible with
pre-commit configurations and hooks", it is "a single binary with no
dependencies", and it "does not require Python or any other runtime".

Install, any of:

```sh
uv tool install prek        # or: uvx prek
pip install prek            # or: pipx install prek
brew install prek           # or: mise use prek
cargo install --locked prek # or: cargo binstall prek
npm add -D @j178/prek       # or: pnpm add -D @j178/prek, bun add -D @j178/prek
```

Then `prek install` registers the hook.

Config is `.pre-commit-config.yaml` (drop-in) or `prek.toml` (native).
`prek self update` updates the binary.

Compared with pre-commit it adds parallel environment setup, shared hook
environments, hook groups, file filters, dry runs, and checksum-pinned
updates. Use it when the pre-commit hook catalogue is what you want but the
Python setup cost is not.

## Plain git, no runner

```sh
mkdir -p .githooks
git config core.hooksPath .githooks
```

Then `.githooks/pre-commit` and `.githooks/pre-push`, each executable. This is
the same mechanism Husky uses under the hood.

No dependency, no install step, and the hooks are committed like any other
file. This is the right answer for a repo with no Node toolchain, and for a
repo that wants zero dependencies.

## Gotchas that make a hook silently not run

1. **The file is not executable.** `chmod +x .githooks/pre-commit`.
2. **`core.hooksPath` points somewhere else.** `git config core.hooksPath`
   prints it. When it is set, `.git/hooks/` is ignored entirely.
3. **`prepare` never ran.** Husky's hooks land only after an install runs the
   `prepare` script. A fresh clone with no install has no hooks.
4. **The hook exits 0 when it should fail.** In `sh`, a failing command only
   fails the script if it is the last one. Put `set -e` at the top, or end
   with `cmd || exit 1`.
5. **The hook was skipped on purpose.** `git commit --no-verify` skips
   `pre-commit` and `commit-msg`; `git push --no-verify` skips `pre-push`.
   Agent commits may skip hooks too, which is why CI has to mirror them.
6. **The tool is not a dependency.** A hook that calls `npx eslint` when eslint
   is not installed prompts to install it, and then hangs or fails.
7. **The formatter rewrote the tree but nothing re-staged it.** The commit
   then carries the pre-format content. lint-staged handles this; a hand
   written hook has to do `git add` itself.
8. **The hook is slow.** A 30-second commit hook teaches `--no-verify`, which
   turns off every other check with it. Keep `pre-commit` under 2 seconds
   (`mattpocock/cookout` writes that number down as `PRE_COMMIT_SECONDS = 2`)
   and move the slow checks to `pre-push`.
9. **Nothing was staged, so the hook had nothing to check.** lefthook skips
   every job when the staged set is empty, and the hook passes without a word.
   If that silence is not acceptable, guard the commit itself.
10. **A file is staged and also has unstaged changes.** A formatter then
    judges text that is not what gets committed, and the result depends on
    which version it saw. Refuse the commit instead. `mattpocock/cookout`
    does this in `scripts/refuse-partially-staged.sh`:

    ```sh
    partial=$(comm -12 <(git diff --name-only | sort) \
                        <(git diff --cached --name-only | sort))
    [ -z "$partial" ] || { echo "Partially staged: $partial" >&2; exit 1; }
    ```

11. **lint-staged's stash collides with another worktree.** lint-staged hides
    unstaged changes with `git stash`, and `refs/stash` is shared by every
    worktree of the repo, so two worktrees can clobber each other's stash.
    `mattpocock/sandcastle` passes `--no-stash` for that reason.
