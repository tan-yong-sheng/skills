# Agents, sources, tools

## The four built-in agents

Feynman delegates to these when the task is wide enough to need it. Narrow
tasks stay lead-owned, and the lead agent then cites and reviews itself.

| Agent | Thinking | Job |
|---|---|---|
| `researcher` | high | broad search, then narrowing; runs 2-4 reworded queries per question and merges results instead of trusting one ranking; writes an evidence table with stable numeric source IDs to the output path the workflow assigns |
| `verifier` | medium | inserts inline citations, fetches every URL, checks the source actually supports the claim it is attached to, cross-checks each DOI/arXiv id in two indexes for title/year/author mismatch, removes or softens anything unsupported |
| `reviewer` | - | checks the cited draft for unsupported claims, logical gaps, single-source critical claims, and overstated confidence; FATAL issues are fixed and re-reviewed, MAJOR issues become Open Questions |
| `writer` | - | produces the draft from collected findings |

Verifier behaviour worth knowing: it does not write "verified" or "confirmed"
unless the evidence is present, and when it removes material it adds a
`Removed Unsupported Claims` section. So a Sources section that lists a
source nothing cites is a defect to report, not a rounding error.

## Source routing

The researcher's default routing, useful when you need to sanity-check a
result or suggest a narrower prompt:

| Need | First choice | Then |
|---|---|---|
| general ML/CS papers | Semantic Scholar (citation-sorted) | Feynman alpha search when logged in |
| biomedical papers | PubMed, then Europe PMC for open-access full text | Semantic Scholar for citation counts |
| citation graph | OpenAlex citations and references | Semantic Scholar citation counts |
| conceptual or recent work a keyword search misses | OpenAlex semantic search | Semantic Scholar by relevance |
| web, docs, repos, grey literature | web_search | fetch_content on the best results |
| known paper id | arXiv id or Crossref DOI lookup | fetch_content on `arxiv.org/html/<id>` |

## Tools

- **alphaXiv** - `feynman alpha search "query"`, `feynman alpha get <id-or-url>`,
  `feynman alpha ask <id-or-url> "question"`, `feynman alpha code <github-url> [path]`.
  Inside a Feynman shell the researcher calls it through the shell as
  `feynman alpha ...`, never as a bare `alpha` binary.
- **Web** - `web_search` and `fetch_content`, plus `feynman search status` /
  `feynman search set <provider>` for the provider configuration.
- **Science database** - `feynman_science_database_search` covers Semantic
  Scholar, OpenAlex, PubMed, Europe PMC, arXiv, and Crossref.
- **Hugging Face** - `hf_dataset_info`, `hf_repo_files`, `hf_repo_read_file`,
  used to check dataset availability and schema.
- **Preview** - browser rendering of drafts; `pandoc` must be installed for
  PDF export. `feynman setup preview` installs or verifies it.

## Machine state worth checking

`feynman status` reports the ones that change results:

- Pandoc missing - HTML preview works, PDF export does not.
- Web access provider unset - the run degrades to whatever is reachable.
- alphaXiv signed out - the researcher falls back to Semantic Scholar.
- Exa rate limit (429) - one search provider refused mid-run; the run
  continues with the other providers and the plan records the gap.

## Model compliance

The workflow prompts state a required artifact list, but not every model
honours it. Observed on this machine (2026-12-13), same prompt, same
workflow, same date:

| Model behaviour | Result |
|---|---|
| wrote every required file | all 5 required artifacts on disk; `Verification: PASS WITH NOTES` |
| wrote only the plan | the closing message named a provenance file and a brief; neither existed. On a second topic it also stopped after the plan, having done the web searches |
| wrote the summary, skipped the raw file | `outputs/<slug>-summary.md` present, `outputs/.notes/<slug>-raw.txt` missing. The summary itself was good - the run is still incomplete, because the source was never kept on disk |

The second row is the dangerous one: the model does the research and writes a
good plan, then stops. The output looks complete in the transcript, so
nothing signals the problem except the missing files.

The third row is the same class of failure at a smaller scale: a partial
run whose visible output is fine.

The failure mode is silent. Always list the directory yourself before
reporting - `scripts/feynman-run` does this and exits non-zero.

## Exit codes, timeouts, and the second pass

`scripts/feynman-run` maps what happened on disk to an exit code:

| Code | Meaning |
|---|---|
| 0 | the artifact contract was met |
| 1 | the run wrote none of the required files |
| 2 | usage error, or an interactive workflow |
| 3 | feynman exited non-zero |
| 4 | timed out with nothing on disk |
| 5 | partial: the run left usable work behind but did not finish |

Exit 5 also covers the case where the main contract was met but the review
pass did not complete: the report exists, the second pair of eyes did not
happen, and the caller needs to know that. The review pass counts as
incomplete when it missed its contract, or when it wrote its files and then
exited non-zero.

Exit 5 is the one worth understanding. A run that got halfway leaves the
plan and the drafts on disk and no final report. Treating that as a plain
failure throws away usable work; treating it as success passes off a
half-finished brief. It gets its own code so the caller can re-run it.

Default timeouts, in seconds: `summarize` 600, `review`/`audit`/`compare`/
`draft` 1200, `deepresearch`/`recipe` 1800, `lit` 2700. One global limit
could not fit both ends - `lit` was cut off at 1400s mid-run - and a timeout
is a failed run, so the limit should fit the workflow's normal cost.
`--timeout` overrides it. The review pass keeps its own 2700s limit, which
`--timeout` does not change.

## The in-run verifier is not the gate

Observed on this machine (2026-12-13), a `lit` run reported
`Verification: PASS WITH NOTES` on a report that contained a fabricated
example and an unsupported "faster" claim, both of which a separate
`review` pass caught.

The in-run verifier checks the draft against the citations it can see. It
does not re-read the sources. So `scripts/feynman-run` runs the `review`
workflow over the finished `deepresearch` or `lit` report, in its own
workspace `<slug>-review`, and prints the severity-tagged findings. Pass
those findings on to the user: a fabricated example is a failure of the
report even though the artifact contract was met and the exit code is 0.

`--no-review` skips the second pass.

## Sessions are per topic

The session store is `<workspace>/<slug>/.sessions`, one per topic, so a run
cannot continue another topic's work. Resuming is refused (`--continue`,
`--resume`, `-c`, `-r`): the shared store meant a `--continue` could pick up
a different topic's session, and the run then answered about the wrong
question.

This table describes behaviour, not a shortlist. The agent must not choose a
model from it: when a run comes back short, the user picks the replacement.

## Observed artifact layout

A `deepresearch` run writes:

```
outputs/.plans/<slug>.md
outputs/.drafts/<slug>-research-direct.md   # direct-search mode only
outputs/.drafts/<slug>-draft.md
outputs/.drafts/<slug>-cited.md
outputs/.drafts/<slug>-verification.md
outputs/<slug>.md
outputs/<slug>.provenance.md
```

`review` writes `outputs/.plans/<slug>-review-plan.md`,
`outputs/.drafts/<slug>-review-evidence.md`, `outputs/<slug>-review.md`.
`summarize` writes `outputs/<slug>-summary.md` and
`outputs/.notes/<slug>-raw.txt`.

## The slug is the model's, not yours

Every workflow prompt opens with "derive a short slug from the topic", and
the CLI exposes no flag to set it. Observed on this machine (2026-12-13):

| Run | Prompt | Files written |
|---|---|---|
| `summarize` | a URL | `outputs/example-com-summary.md` |
| `compare` | "Compare PostgreSQL and MySQL index structures" | `outputs/.plans/postgres-mysql-index-structures.md` |
| `recipe` | "ResNet-50 ImageNet training recipe from scratch on 8x A100" | `outputs/.plans/resnet50-imagenet-a100-recipe.md` |

None of those is the slug a caller would guess from the prompt. Two
consequences:

- **The slug names the workspace folder, not the files.** A run in
  `$FEYNMAN_WORKSPACE/<slug>` can write files whose names carry a different
  slug.
- **Checking artifacts by a guessed name fails.** Verify against the files on
  disk, resolving the slug from them. `scripts/contract.ts` does this.
  `bun test scripts/contract.test.ts` verifies the artifact map against
  Feynman's own prompt templates, so a wrong path fails a test rather than a
  run - but only where Feynman is installed, because the templates are read
  from the local install. Without that install the test is skipped and the
  map goes unchecked.

`scripts/feynman-run` also states the slug in the prompt, which makes the
requested one authoritative most of the time - but a model can still derive
its own, so the check must not depend on the request.
