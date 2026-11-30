# Putting the review on the server

Detailed Step 3 of the parent skill: the three rules for the review layer, how to choose
the reviewer, the self-hosted OpenCodeReview default, the deterministic half (gitleaks +
dependency-review), and what to do when there is no LLM secret. The short version in
SKILL.md carries the ordering rule: a review only the author agent ran is not evidence
that a review happened, and a run that did not happen is not a pass.


Hooks catch what a machine can decide. A code review is a judgement, so it belongs where the
agent cannot skip it and cannot see it coming: a required check on the PR, run by a reviewer
that has never read the session which wrote the code.

Three rules for this layer:

- **A review only the author agent ran is not evidence that a review happened.** Local
  review skills are the fast loop; the required check is the gate.
- **A run that did not happen is not a pass.** If the review step could not run — no secret,
  a timeout, a rate limit — the check must fail loudly. "No findings" and "never looked"
  must never look the same in the log.
- **Deterministic checks ride in the same job.** Secret scanning and dependency review
  cannot be argued with, so they run next to the review.

### Choosing the reviewer

Do not hard-code a vendor. Pick the reviewer at setup time, from evidence, and record the
choice where the next agent will find it.

1. Read the current rankings at https://codereview.withmartian.com/ (source:
   https://github.com/withmartian/code-review-benchmark). It measures precision and recall on
   real PRs, so it rewards catching bugs without flooding the PR with noise. Treat it as one
   input, not a verdict: the leaderboard moves, and it says nothing about cost, data egress, or
   whether the tool can be pinned.
2. Filter by what the gate needs: the reviewer must post a **required status check** that branch
   protection can require; it must be pinnable to a SHA; it must either run self-hosted with your
   own model key or you must accept sending the diff to that vendor; it must fail loudly when it
   cannot run.
3. Record the choice in a comment above the job in `.github/workflows/review.yml` and one line in
   `AGENTS.md`: tool, version or SHA, benchmark date, rank at that date.

If those constraints bite — no third-party egress, no per-seat cost, your own model — the default
is OpenCodeReview. It is not on the Martian leaderboard because it is a CLI you run with your own
key, not a hosted review product, so the benchmark cannot rank it. The YAML below is that default,
not a recommendation that it beat the field.

### The self-hosted default (OpenCodeReview)

If the repo has `ocr` available (OpenCodeReview), its GitHub Action is the shortest path:

```yaml
# .github/workflows/review.yml
name: review
on:
  pull_request:
    types: [opened, synchronize, reopened]
permissions:
  contents: read
  pull-requests: write
jobs:
  ai-review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - uses: alibaba/open-code-review@<sha>   # pin the SHA, never @main
        with:
          ocr_version: "x.y.z"                 # pin the CLI the action installs
          llm_url: ${{ secrets.OCR_LLM_URL }}
          llm_auth_token: ${{ secrets.OCR_LLM_AUTH_TOKEN }}
          llm_model: ${{ vars.OCR_LLM_MODEL }}
```

Pin both the action SHA and `ocr_version`. The action installs the CLI from npm at run time,
so a floating reference hands a stranger the keys to the repo's review.

### The deterministic half

```yaml
  secrets:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - uses: gitleaks/gitleaks-action@<sha>
  deps:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/dependency-review-action@<sha>
```

Prefer tools that need no binary the workflow downloads. `gitleaks` and
`dependency-review` install nothing, run in seconds, and have no history of a compromised
release. Skip `trivy`: it was compromised repeatedly in 2026 — a malicious release,
force-pushed action tags, malicious Docker images, a stolen maintainer account — which is the
risk a security gate exists to reduce, not add.

`security-audit` is prompt-only and has no CLI, so its CI form is either a workflow that calls
a model with the attack-class files, or the deterministic subset above plus a person on the
paths that matter. Say which one you installed; do not imply the prompt skill runs in CI.

### If there is no LLM secret

Stop and say so. Do not invent a check that cannot run: branch protection pointing at a check
that never goes green blocks every PR forever. Install the deterministic job, leave branch
protection on it, and tell the owner exactly what the review check needs.

