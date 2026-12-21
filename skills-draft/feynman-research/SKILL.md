---
name: feynman-research
description: Run a source-heavy research workflow through the Feynman CLI (deepresearch, lit, audit, review, replicate, recipe, compare, draft, autoresearch). Use when the user asks for deep research, a literature review, a paper-vs-code audit, a research critique, a replication plan, an ML training recipe, a source comparison, a paper-style draft, or a bounded experiment loop. Returns cited artifacts under outputs/ and papers/ with a provenance sidecar.
metadata:
  version: 0.2.1
  created: "2026-12-13"
  updated: "2026-12-22"
  credits:
    skill: deep-research
    author: Companion-Inc
    url: "https://github.com/Companion-Inc/feynman/blob/da168acaca670f815233b6dd6ddd6abdeed68a0d/skills/deep-research/SKILL.md"
    sha: "da168acaca670f815233b6dd6ddd6abdeed68a0d"
    synced: "2026-12-13"
    role: reference
  sources:
    - url: "https://github.com/Companion-Inc/feynman/blob/cc384a586a57a662f89b612764cc0988d6fc651b/website/src/content/docs/reference/cli-commands.md"
      sha: "cc384a586a57a662f89b612764cc0988d6fc651b"
      synced: "2026-12-13"
      role: reference
    - url: "https://github.com/Companion-Inc/feynman/blob/4c5ed0a2872f005dccbb264d00da6123eceb0abd/website/src/content/docs/reference/slash-commands.md"
      sha: "4c5ed0a2872f005dccbb264d00da6123eceb0abd"
      synced: "2026-12-13"
      role: reference
    - url: "https://github.com/Companion-Inc/feynman/blob/ef0afb64defe540c32fb056feccb71e5c06426e2/website/src/content/docs/workflows/deep-research.md"
      sha: "ef0afb64defe540c32fb056feccb71e5c06426e2"
      synced: "2026-12-13"
      role: reference
    - url: "https://github.com/Companion-Inc/feynman/blob/4c5ed0a2872f005dccbb264d00da6123eceb0abd/website/src/content/docs/agents/researcher.md"
      sha: "4c5ed0a2872f005dccbb264d00da6123eceb0abd"
      synced: "2026-12-13"
      role: reference
---

# Feynman research workflows

Feynman is a research shell with its own evidence pipeline: it plans, gathers
from papers and the web, cites, critiques, and writes a provenance sidecar.
This skill is the driver for it - pick the right workflow, run it headlessly,
and verify the artifacts before reporting anything.

## Preflight

Run once per session:

```sh
feynman status
```

Check three things it prints:

- **Model valid** - if not, stop and ask the user to run `feynman setup`.
  Never supply or invent an API key.
- **Web access** - without it the run degrades to partial sources.
- **alphaXiv** - `alpha status` shows whether the user is signed in.

`feynman doctor` diagnoses config, auth, and the Pi runtime.

Note the model it prints. The workflow's own verification depends on the model
following the artifact contract, and models differ here: some write every
required file, while others complete the research, print a full cited brief,
and write only the plan - reporting files that are not on disk. If a run ends
with a summary but no artifacts, re-run with a model the user names (or one
already seen to comply) before blaming the workflow. Never pick a model
yourself: the user's choice governs. `references/agents-and-tools.md` records
which models have been observed to comply.

## Pick the workflow

| The ask | Command |
|---|---|
| deep research on a topic | `feynman-run deepresearch` |
| literature review (topic, lab, or author) | `feynman-run lit` |
| critique an existing artifact | `feynman-run review` |
| check a paper against its code | `feynman-run audit` |
| find an ML training recipe | `feynman-run recipe` |
| compare sources | `feynman-run compare` |
| write a paper-style draft | `feynman-run draft` |
| summarize one source | `feynman-run summarize` |
| reproduce a paper or claim | `feynman replicate` (needs a human) |
| bounded experiment loop | `feynman autoresearch` (needs a human) |

Read `references/workflows.md` for each workflow's inputs, output paths, and
the case where it is the wrong tool.

## Run it

`scripts/feynman-run` is the driver. It pins the workspace, runs the workflow,
and checks the artifact contract on disk:

```sh
<skill dir>/scripts/feynman-run deepresearch --slug <slug> "<prompt>"
```

- `--slug` is required and must be lowercase hyphenated words. It names the
  workspace folder and the file slug, so both agree.
- The workspace is `$FEYNMAN_WORKSPACE/<slug>` (default
  `$HOME/feynman-workspace`). Every topic gets its own folder.
- The script prints the artifact paths on stdout and the run's `Verification:`
  line on stderr.
- **Exit 0 means the contract was met.** Exit 1 means the model finished the
  work without writing any of the files; exit 3 means feynman itself failed;
  exit 4 is a timeout with nothing on disk; exit 5 is **partial** - the run
  left usable work behind but did not finish. Exit 5 has three causes: some
  required artifacts exist but the contract is not met; feynman exited
  non-zero after writing artifacts, so the run stopped before the review
  pass; or the main contract passed but the review pass itself did not
  complete. Either way the run needs a second pass, not a restart from
  nothing.

Other flags: `--model <provider/model>`, `--thinking <level>`,
`--timeout <seconds>` (defaults per workflow, see below), `--workspace <dir>`,
`--session-dir <dir>`, `--keep-session`, `--no-review`.

**Timeouts.** The default is per workflow, because one limit cannot fit both
ends of the range: `summarize` 600s, `review`/`audit`/`compare`/`draft`
1200s, `deepresearch`/`recipe` 1800s, `lit` 2700s. `--timeout` overrides it
for one run. The review pass keeps its own 2700s limit, so a short
`--timeout` does not bound the second pass.

**The review pass.** After `deepresearch` or `lit` meets its contract, the
script runs the `review` workflow over the finished report, in its own
workspace (`<slug>-review`), and prints the severity-tagged findings it
produced. The in-run verifier is not enough on its own - it reported "PASS
WITH NOTES" on a report that carried a fabricated example. `--no-review` skips
the second pass. The run's exit code does not change when the review finds
problems: a finding is something to report, not a failure. When the review
pass itself does not complete - it missed its contract, or it wrote its files
and then exited non-zero - the run exits 5 - the main contract passed,
and only the second pass has to be re-run.

**Sessions.** Each topic gets its own session store at
`<workspace>/<slug>/.sessions`, so a run can never resume another topic's
work. Resuming is refused outright (`--continue`, `--resume`, `-c`, `-r`):
if you need the previous context, say it in the prompt instead.

**On the slug.** Feynman has no flag to set a slug - every workflow prompt
opens with "derive a short slug from the topic", so the model picks its own
and it rarely matches the one you asked for. `feynman-run` states the slug
in the prompt to make it authoritative, and when the model derives its own
anyway, the contract check falls back to the slug it actually used. The
workspace folder is always the slug you passed.

`scripts/feynman-w` is the same thing with a friendlier surface, and it also
pins `--cwd` for non-workflow commands (`status`, `setup`, `alpha`):

```sh
<skill dir>/scripts/feynman-w status
```

Underneath it is the plain CLI, which is fine when you want the raw thing:

```sh
feynman <workflow> "<prompt>" --cwd <target-dir>
```

Useful CLI flags: `--model <provider/model>`, `--thinking <off|minimal|low|
medium|high|xhigh|max>`, `--no-session`, `--export <session.jsonl> [out.html]`,
`--service-tier <tier>`.

Each workflow writes a plan to `outputs/.plans/<slug>.md` before searching.
Add "show me the plan first" to the prompt to stop there for review.

`/autoresearch` and `/replicate` ask for the execution environment
(local, venv, Docker, Modal, RunPod, or plan only) and wait for approval.
The script refuses to run them for that reason. Answer for the user only if
they told you which; otherwise let Feynman ask.

## Verify before reporting

`feynman-run` already checked the artifact contract on disk - its exit code
is the first gate. What remains is reading what came back:

1. **Plan** - `outputs/.plans/<slug>*.md` shows the task ledger and the
   verification log. Intermediate files under `outputs/.drafts/` and
   `outputs/.notes/` are the raw trail.
2. **Citations** - inline references resolve to real sources, and the
   Sources list covers every citation.
3. **Review findings** - after `deepresearch` and `lit`, read the review
   report and pass its severity-tagged findings on to the user. A fabricated
   example or an unsupported claim in the report is a failure of the run even
   though the artifact contract was met.
4. **Degradation** - a failed tool, an unparseable PDF, or an unreachable
   source is recorded as `Verification: BLOCKED` or `PASS WITH NOTES` rather
   than hidden. Read the plan and the sidecar; report what came back degraded
   instead of presenting the brief as complete.

The script checks that files exist, not that they are good. A brief that is
on disk and wrong is still a failure - read the `Verification:` line and the
provenance sidecar before reporting.

## Report

Give the artifact paths and the headline findings. Do not re-summarize the
whole document - the user can read it, and the point of Feynman is that the
citations are checkable.

## Reference

- `references/workflows.md` - per-workflow contract: inputs, outputs, when not to use.
- `references/agents-and-tools.md` - the four built-in agents, source routing, tool availability, model compliance.
- `scripts/feynman-run` - the driver (TypeScript; `scripts/feynman-run` picks the runtime).
- `scripts/feynman-w` - same, plus `--cwd` pinning for non-workflow commands.
- `scripts/contract.ts` - the artifact contract map and the disk check.
