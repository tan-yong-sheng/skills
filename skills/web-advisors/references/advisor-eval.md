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

Results land in the `--out` file and are graded immediately:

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

Two advisors, 21 questions each, 0 failures, no truncation:

| advisor | mean | full | clean |
|---|---|---|---|
| chatgpt | 0.836 | 8 | 21 |
| gemini | 0.791 | 7 | 21 |

Read carefully:

- **Both are clean on traps.** Neither confidently asserts the wrong
  approach. The folklore risk that motivated the trap design did not
  materialise on this question set.
- **The gap is small and mostly phrasing.** Both gave the same correct
  architecture answer on arch-01; chatgpt happened to say "in-memory" where
  gemini said "in-process". A 0.045 mean gap is within the noise of one
  person's key choices, not evidence one advisor is better.
- **arch-03 is the honest hard case.** Both said "do not adopt Kafka, use
  async jobs"; neither named the modular-monolith pattern. The question
  rewards vocabulary, and both answers are substantively right.

**What this run cannot tell you:** claude never returned a reply (it
submitted but produced no response within the timeout) and perplexity was
quota-limited. Two advisors is half the stack. Re-run when all four are
available before drawing a routing decision.

## Two faults the eval exposed (both now fixed)

The first run failed on claude and perplexity. Neither cause was the
advisor's fault, and both were invisible from the adapter's own output.

**1. Claude never painted the reply in a background tab.** The ask
submitted, the server finished the turn, Claude's own status announcer
said "Claude finished the response" - and no assistant message was ever
rendered into the DOM. The adapter polled for a node that was never
going to appear, then reported `EMPTY_RESULT` on a question Claude had
answered. The tell was the status announcer saying "finished" while the
chat column stayed a few hundred characters long.

`Page.bringToFront` before the ask fixes it: 2m16s timeout -> ~10s.
The automation browser is headless-on-Xvfb, so raising a tab there does
not touch the user's desktop. Do not skip this for claude.

**2. The retry used the wrong recovery action.** Navigating to a fresh
chat does not clear a wedged page; a hard reload does. The retry now
reloads and settles on real DOM content before re-reading.

Both faults looked identical from the outside - "empty result" - and
neither was the advisor failing. **When every advisor of one site fails
the same way, look at the browser before blaming the site.**

A related trap: `advisor-cdp-target.cjs` read only
`OPENCLI_CDP_ENDPOINT` while `advisor-ask.sh` set `OPENCLI_CDP_PORT`. A
manual run against a non-default port was silently answered by a dead
browser, which looks exactly like "the site is broken". Both now honour
`OPENCLI_CDP_PORT`.

**3. Perplexity's quota wall looked like a broken UI.** After the first
eight questions perplexity failed every remaining ask with
`COMPOSE_FAILED: Could not submit prompt ... Perplexity UI may have
changed`. The composer was there, the Submit button was there and enabled,
and a real mouse click on it did nothing. The cause was a fixed overlay
(`fixed inset-0 bg-black/50 pointer-events-auto`) sitting on top of the
button, saying "You've reached your free search limit".

Two lessons:

- A real mouse click that does nothing means something is covering the
  target, not that the target is broken. Check `elementFromPoint` and the
  `pointer-events` of the button's ancestors before blaming the adapter.
- The error message pointed at the wrong thing. The perplexity adapter now
  detects the quota overlay before submitting and reports
  `QUOTA_EXHAUSTED` with the notice text, so the reason is the quota and
  not "the UI may have changed".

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
