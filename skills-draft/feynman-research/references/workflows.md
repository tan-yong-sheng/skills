# Workflow contracts

One entry per workflow: what it takes, what it writes, when it is the wrong
tool. Output paths are relative to the run's `--cwd`.

## deepresearch

- **Takes**: a topic. Add "show me the plan first" to review before searching.
- **Writes**: `outputs/.plans/<slug>.md`, `outputs/.drafts/<slug>-draft.md`,
  `outputs/.drafts/<slug>-cited.md`, `outputs/.drafts/<slug>-verification.md`,
  `outputs/.drafts/<slug>-research-direct.md` (direct-search mode only),
  `outputs/.drafts/<slug>-revised.md` (only when review fixes need a rewrite),
  the final `outputs/<slug>.md` (or `papers/<slug>.md`), and
  `<slug>.provenance.md` next to it.
- **Pipeline**: plan -> scale decision (direct search, or 2-6 researcher
  agents) -> gather -> draft -> cite (verifier) -> review (reviewer) -> deliver.
  In direct-search runs the lead agent cites and reviews itself.
- **Degradation**: a failed tool or source still produces output, marked
  `Verification: BLOCKED` or `PASS WITH NOTES`.
- **Steering**: constraints in the prompt narrow the search ("only 2025
  papers", "only empirical results"); "ask for comprehensive coverage" forces
  researcher agents on a topic that would otherwise be treated as an explainer.
- **Not for**: a survey of one narrow known body of work (use `lit`), or a
  question answerable from a single document (use `summarize`).
- **Second pass**: `scripts/feynman-run` runs the `review` workflow over the
  finished report and prints its severity-tagged findings. The in-run
  verifier does not re-read the sources, so it can pass a report that carries
  a fabricated example.

## lit

- **Takes**: a topic, lab, PI, or author. Biomedical questions work best
  framed as PICO/PICOS; the researcher agent then searches PubMed first and
  Europe PMC for open-access full text.
- **Writes**: `outputs/.plans/<slug>.md`, `outputs/<slug>.md`,
  `outputs/<slug>.provenance.md`. For a lab or author it also writes `notes/<slug>-publications.md` (publication log
  with titles, years, venues, URLs/DOIs, and gaps).
- **Shape**: findings split into consensus, disagreements, open questions.
  Wide sweeps delegate to researcher agents; narrow topics are searched directly.
- **Not for**: comparing papers you already have (use `compare`), or
  criticising a single artifact (use `review`).
- **Second pass**: `scripts/feynman-run` runs the `review` workflow over the
  finished review and prints its severity-tagged findings. Observed on this
  machine: the in-run verifier reported `PASS WITH NOTES` on a review that
  contained a fabricated example and an unsupported "faster" claim.

## review

- **Takes**: a local file path, an arXiv id, or a URL.
- **Writes**: `outputs/.plans/<slug>-review-plan.md`,
  `outputs/.drafts/<slug>-review-evidence.md`, and `outputs/<slug>-review.md`
  with Summary Assessment, Strengths, Critical/Major/Minor Issues,
  Reproducibility and Verification, Inline Annotations, Recommendation, Sources.
- **Blocked inputs**: a PDF that will not parse or an unreachable source still
  gets a review; the affected checks are marked `Verification: BLOCKED` and
  kept separate from real weaknesses.
- **Focus**: put it in the prompt ("focus on the statistical methodology",
  "check the claims in Section 4 against the experimental results").
- **Not for**: grounding a review in new sources; run `lit` or `deepresearch`
  first if the artifact has no citation base.

## audit

- **Takes**: a paper (arXiv id, DOI, or URL) and optionally its repo URL.
- **Writes**: `outputs/<slug>-audit.md` with mismatches (code differs from
  the paper), missing code, ambiguous defaults, and reproduction risks, then a
  Sources section.
- **Not for**: reproducing the result - an audit finds the discrepancies,
  `replicate` runs the thing.

## replicate

- **Takes**: a paper or a specific claim. Distinguishes verified, inferred,
  and missing details; unchecked details are marked unverified.
- **Writes**: a plan plus, if you choose an executable environment, notes,
  scripts, raw outputs, and results on disk. Multi-step runs append to
  `CHANGELOG.md`.
- **Blocks on**: Feynman asks where to run (local, venv, Docker, Modal,
  RunPod, or plan only) and installs nothing before the choice.
- **Not for**: checking whether code matches the paper (use `audit`).

## recipe

- **Takes**: an ML task - dataset choice, benchmark setup, fine-tuning setup.
- **Writes**: ranked, implementable recipes backed by papers, datasets, docs,
  and code.
- **Not for**: a finished training run; `autoresearch` loops on a benchmark.

## compare

- **Takes**: a topic (Feynman finds the sources) or explicit source ids.
- **Writes**: `outputs/<slug>-comparison.md` with a matrix (source, key claim,
  evidence type, caveats, confidence), agreement/disagreement/uncertainty kept
  separate, tables and Mermaid diagrams, and a Sources section.
- **Not for**: a chronological survey (use `lit`).

## draft

- **Takes**: a topic, or notes already collected.
- **Writes**: `papers/<slug>.md` with title and abstract, problem, related
  work, method, evidence, limitations, conclusion, and a Sources appendix.
  Equations in LaTeX, quantitative comparisons as Markdown tables,
  architectures as Mermaid. The plotting script is saved next to the draft.
- **Provenance rule**: missing results, figures, tables, or benchmarks become
  labeled placeholders or proposed experiments - never plausible-looking data.
- **Not for**: a chat answer; use `deepresearch` for a cited brief.

## autoresearch

- **Takes**: what to optimize, the benchmark command, the metric (name, unit,
  direction), the files in scope, and an iteration cap (default 20).
- **Writes**: `autoresearch.md`, `autoresearch.jsonl`, `autoresearch.sh` in
  the workspace, plus `CHANGELOG.md` entries at the baseline and milestones.
- **Blocks on**: Feynman shows target, benchmark, files, environment, and
  iteration limit and waits for approval. `/autoresearch off` stops and keeps
  the data; `/autoresearch clear` deletes the loop state.
- **Reporting rule**: list every configuration tried - kept, reverted, failed -
  with its metric, and say how the result varies across settings and seeds.
  A single best run is not an effect.

## summarize

- **Takes**: a paper, report, README, local artifact, or PDF.
- **Writes**: `outputs/<slug>-summary.md` with the source kept on disk
  (`outputs/.notes/<slug>-raw.txt`) instead of in context. Verified against a
  local file on this machine.
- **Not for**: multi-source synthesis (use `deepresearch` or `lit`).
