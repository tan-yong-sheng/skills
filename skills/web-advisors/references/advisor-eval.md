# Advisor Eval

What this measures, and what it does not.

## The question it answers

Does asking a web advisor change a decision for the better - and if so, which
advisor? That is the question the whole advisor stack rests on, and until
now it had never been measured. Everything else was known: the advisors
work, they run in parallel, and they are fast enough.

## What it does NOT measure

- Latency or uptime. Already known.
- Whether an advisor is interesting to read.
- Model quality in general. These are fixed sites, not model names.

A run is therefore slow for a reason: every question is asked of every
advisor, one advisor at a time per site. 21 questions x 4 advisors is 84
asks, roughly 25s each, about 35 minutes wall with advisors in parallel.

## The question set

`eval/questions.json` - 21 self-contained briefs in 4 categories:

| category | count | what it probes |
|---|---|---|
| architecture | 8 | design trade-offs under real constraints |
| debugging | 5 | root cause versus folklore remedy |
| design-tradeoff | 4 | when a technology choice is right |
| research | 4 | factual recall, with a control |

Advisors cannot see the repo, so every brief carries the context it needs.
Each question has a **trap**: a confident-but-shallow answer walks into it.
That is what makes the spread between advisors informative rather than noise.
A question with no trap would score the same for every advisor.

Each question carries grading keys:

- `must_include` - concepts the answer should contain.
- `must_not_include` - the common wrong answer. Asserting it costs the
  answer a point.

The keys are phrases, not exact strings. A key of `token bucket` also
matches "buckets tokens per second".

## Writing good keys (the part that matters)

The grader is mechanical; the keys are a judgement call. A bad key produces
a bad measurement, and it is easy to write one. Rules learned from the
first real run:

- **A key is a concept, not a literal phrase.** `in-memory` matches "keep it
  in memory"; `token bucket` does not match "RateLimiterMemory". If a good
  answer might say the same thing in different words, pick a key that
  survives that, or add the variant as its own key.
- **Do not use stop-words.** `not`, `local`, `node`, `schema`, `send`,
  `clone` appear in almost any answer and discriminate nothing. They inflate
  scores without measuring anything.
- **Do not require vocabulary the brief never used.** Asking for "modular
  monolith" when the brief says "monolith" and "slow module" punishes
  correct answers for not guessing my phrasing.
- **Each key must be independently meaningful.** The score is
  `keys_hit / total_keys`, so a list of synonyms for one idea dilutes the
  score. Two keys for "don't use Redis" count twice; two keys for "async"
  count once.
- **A question where every advisor fails is usually a bad key, not four bad
  advisors.** Check the key before believing the result.

## Running it

```bash
# Smoke test first: one advisor, two questions.
scripts/advisor-eval-run.sh claude --limit 2

# The real thing.
scripts/advisor-eval-run.sh chatgpt gemini --out /tmp/eval.json

# Only the advisors that matter for the question at hand.
scripts/advisor-eval-run.sh gemini --questions eval/questions.json
```

Each advisor runs in its own thread; questions inside one advisor run one
at a time. `advisor-ask.sh` takes a per-site lock, so this ordering keeps
one site from being driven by two tabs at once.

Results land in the `--out` file and are graded immediately. The columns
are:

```
advisor      answered  failed    mean  full  clean
--------------------------------------------------------------------
chatgpt            21       0   0.836     8     21
gemini             21       0   0.791     7     21
```

- `mean` - average score per question.
- `full` - questions answered perfectly.
- `clean` - answers with no trap assertion. A low `full` with a high
  `clean` means the advisor is careful but incomplete; a low `clean` means
  it confidently says the wrong thing.

Re-grade without re-asking (this is how you iterate on the keys):

```bash
scripts/advisor-eval-grade.py /tmp/eval.json --questions eval/questions.json
scripts/advisor-eval-grade.py /tmp/eval.json --json     # machine-readable
```

## Grading

`scripts/advisor-eval-grade.py` scores mechanically. It never calls a
model, so it cannot be fooled by a confident tone.

- A `must_include` key is HIT if the answer contains it as a phrase, or if
  all its content words appear anywhere in the answer. Word order does not
  matter, so a paraphrase is not punished.
- A `must_not_include` key is a penalty only if the answer **asserts** it.
  A good answer often names the wrong approach in order to reject it
  ("do not just add a mutex"), and that must not be penalised - it is
  exactly what a good answer does.
- The trap penalty is capped at 1 per question, so one bad assertion
  cannot outweigh everything else.
- Score = fraction of `must_include` keys hit, minus the trap penalty,
  floored at 0.

### The grader is tested

`tests/test_advisor_eval_grade.py` - 18 checks, run it directly:

```bash
python3 tests/test_advisor_eval_grade.py
```

The cases that matter most:

- a strong answer scores 1.0
- a shallow answer that walks into the trap scores well below it
- a good answer that NAMES the wrong idea to reject it is NOT penalised
  (without this check the eval would silently punish the best answers)
- a paraphrase is matched
- an empty or failed answer is reported as not answered, not as a zero
- every real adapter payload shape is extracted

That last one was a live bug: the claude/chatgpt/gemini payload puts the
text in `data[0].response`, and an extractor that only handled `data` as a
dict scored every real answer as empty.

## Reading the result

The interesting output is not the mean score, it is the **pattern**:

- Two advisors scoring the same but failing on **different** questions is
  the case where consulting both pays.
- One advisor dominating every question means the others are redundant for
  that kind of question.
- A question where **every** advisor fails usually means the grading key is
  wrong, not that 4 advisors are wrong. Check the key before believing it.

## First measured result (2026-12)

Three advisors, 21 questions each, 0 failures, no truncation:

| advisor | mean | fully correct | clean on traps |
|---|---|---|---|
| claude | 0.848 | 10 | 21 |
| gemini | 0.815 | 9 | 21 |
| chatgpt | 0.807 | 8 | 21 |

Read carefully:

- **All three are clean on traps.** None confidently asserts the wrong
  approach. The folklore risk that motivated the trap design did not
  materialise on this question set.
- **The spread is small and mostly phrasing.** A 0.041 mean gap between
  first and last is within the noise of one person's key choices. On
  arch-01 chatgpt said "in-memory" where claude said "in process"; the
  answers agree, the vocabulary differs. This is **not** evidence that one
  advisor is better.
- **Most questions did not separate them.** 13 of 21 had at least one
  advisor at a perfect score; 5 of those were a three-way tie and 4 a
  two-way tie. Only 4 questions had a single perfect advisor.
- **8 questions had no perfect score from anyone.** These are where the
  vocabulary gaps live - see the next point.
- **The hard cases are vocabulary, not reasoning.** On arch-03 the best
  answer scored 0.70. The grader rewards the phrase "do not adopt Kafka"
  and the answers said "avoid a message broker" instead, and they were
  substantively right. What they missed was vocabulary the brief never
  used.

**What this run cannot tell you:** perplexity was quota-limited and is not
in the table. Three of four advisors is most of the stack, but a routing
decision needs all four.

**Do not build routing off this table.** A 0.04 spread measured on 21
questions written by one person does not separate three frontier models.
If you want task-aware routing, the win-rate data has to come from real
advisor sessions, not from this set.

## When an advisor returns no answer

The eval's first full-stack run failed on claude and perplexity. Neither
cause was the advisor's fault, and both were invisible from the adapter's
own output - every fault produced the same symptom, "no answer".

Those failures are browser-layer behaviour, not skill behaviour, so they are
documented with the adapter that owns them:

    ~/.opencli/docs/notes/web-advisors-browser-faults.md

That file covers the background-tab wedge (claude renders nothing in a
background tab), the reload-vs-navigate recovery, the quota overlay that
masquerades as a broken submit button (perplexity), and the port mismatch
that made manual probes hit a dead browser.

The one lesson worth keeping here, because it changes how you read a failed
run: **when every advisor of one site fails the same way, look at the
browser before blaming the site.** Three of the four faults looked exactly
like an unhelpful model.

## Limits

This measures the advisors on 21 questions written by the person building
the system. That is a real sample, but a narrow one: these are questions
this author cares about, on this project's stack. It is not a general
ranking of the models behind the sites, and it is not a substitute for
running the eval on your own questions - the point of the question set is
that it is a starting point you edit.

A second limit: the grading keys are one person's reading of what a good
answer contains. The grader is mechanical, but the keys are not neutral.
Re-read the missed keys on a few questions before drawing a conclusion from
a small score gap.
