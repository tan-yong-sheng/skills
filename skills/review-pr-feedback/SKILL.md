---
name: review-pr-feedback
description: List, reply to, and resolve pull-request review feedback on GitHub. Use when a merge is blocked by unresolved review threads, or when you need to inspect, answer, or close review comments on a PR.
metadata:
  version: 1.0.1
  created: "2026-11-30"
  updated: "2026-12-12"
  credits:
    skill: babysit-pr
    author: Theo Browne
    url: "https://github.com/t3dotgg/tstack/blob/main/skills/babysit-pr/SKILL.md"
    sha: "6efae364201abc9d9f07443e9caa461f42e51090"
    synced: "2026-11-30"
    role: reference
---

# Review PR feedback

The merge guard refuses `gh pr merge` while any review thread on the PR is
unresolved. This skill lists those threads, lets you answer a reviewer, and
closes the threads whose concern is actually handled.

Needs `python3` and an authenticated `gh` (2.x) on `PATH`; nothing else.
Only `github.com` pull requests are supported — a pull request on a GitHub
Enterprise host is refused, because thread ids live on the host the pull
request came from.

## Never write your own GraphQL

Use `scripts/pr-threads` from this skill's directory (use its absolute path).
It already knows the queries and the pagination rules.

```bash
pr-threads list <pr> [--repo owner/name]
pr-threads reply <pr> --id <ID> --body "text" [--repo owner/name]
pr-threads resolve <pr> (--id <ID> [--id <ID> ...] | --outdated | --all) \
  --disposition addressed|non-actionable [--reason "text"] [--repo owner/name]
```

`<pr>` is a PR number, URL, or branch name. Without `--repo`, the repo comes
from the URL or from the current checkout.

## Listing

`list` prints one line per unresolved thread:

```
- PRRT_kwDOABC123 | src/api.ts:42 | outdated | @greptile-apps: this looks wrong
```

The first field is the thread node id — that is what `reply` and `resolve`
need. `outdated` marks a thread whose diff hunk has moved (the file changed
under it). Only the first 25 unresolved threads are printed; if there are
more, the output says how many were left out.

## Resolving a thread

Read the code before closing a thread. A thread is closed as `addressed` only
when the requested change is actually in the branch — not when you believe it
should be. When the comment does not require a change, close it as
`non-actionable` with a `--reason`; the reason is required, so the decision
stays on the record.

`--outdated` resolves every outdated unresolved thread in one call, `--all`
resolves every unresolved thread. Both refuse to run when the thread listing
was truncated (more threads than the query paged through), so a partial list
is never mistaken for the whole set — pass explicit `--id` values in that
case.

The script checks that each thread belongs to the PR you named, and refuses
to act on a thread from another repository.

## Replying

`reply` posts a reply on the thread without resolving it. Use it when the
reviewer asked a question you can answer now, and the thread still needs the
author to look again. The body must not be empty.

## Tests

The script carries the guards the old tool used to carry, so it has its own
tests. Run them after changing the script:

```bash
python3 -m unittest discover -s tests
```
