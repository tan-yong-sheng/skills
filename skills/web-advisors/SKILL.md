---
name: web-advisors
description: Get a second opinion from web-hosted AI assistants (ChatGPT, Gemini, Claude, Perplexity) through the user's logged-in Chrome via the OpenCLI CDP browser layer. Use for architecture review, design trade-offs, "what would other engineers think", web-grounded research questions, or any one-off question where an outside model's judgment is useful. The web models cannot see your repo - you compose a self-contained brief. Advisor runs never create a window on the user's desktop.
metadata:
 version: 0.5.0
 requires: opencli >= 2.0 (npm i -g @jackwener/opencli), Xvfb, a Chrome/Chromium binary, logged-in sessions on the target sites
 verified: 2026-12-06 against opencli 2.0.3
 sources:
    - "https://github.com/jackwener/OpenCLI"
    - "https://github.com/fedotdev/OCplugin-perplexity (perplexity adapter)"
    - "https://github.com/jackwener/OpenCLI/issues/2874 (claude/ask EMPTY_RESULT)"
---

# Web Advisors

Ask a human-logged-in web AI (ChatGPT, Gemini, Claude, Perplexity, ...) for a one-off opinion through
`opencli`, routed over its **CDP browser layer** so no window ever appears on the user's desktop. These advisors
use the user's browser sessions and consumer subscriptions - **no API keys, no repo access**. You are the courier:
read the code, write the brief, send it, judge the answer.

Use this when a fresh perspective would change a decision - architecture review, trade-off sanity checks, API
design critique - not for routine implementation questions you can answer yourself.

**One-time setup per machine:** the shared transport's `advisor-browser.sh login` opens a visible Chrome window so
the user can log into each advisor site once. It lives outside this skill, at `~/.opencli/scripts/advisor/` (override
with `ADVISOR_TRANSPORT_DIR`). Every later run is invisible. If a run returns `AUTH_REQUIRED` or a
composer-not-visible error, the login expired - ask the user to re-run `login`.

**Not in the roster:** `grok` (free-tier quota), `qwen` (strict rate limits), `zai` (free tier at capacity),
`deepseek`/`yuanbao`/`doubao` (owner decision), `notebooklm` (corpus tool, no `ask`).

## Which advisor for which question

- **Architecture / design trade-off** -> `claude` or `chatgpt` (strongest general reasoning).
- **Web-grounded / "what do people say"** -> `perplexity` (returns citations).
- **Second opinion on a second vendor** -> `gemini` (different training, different blind spots).

Ask **two** advisors when the decision is expensive and the answers might diverge - disagreement is the signal.

## The brief is the whole game

Web advisors cannot see your repo, your files, or your terminal. A vague prompt gets a generic answer.

1. **State the decision**, not the task. "Should X use A or B?" beats "review my code".
2. **Include the constraints that matter**: language, scale, team size, latency budget, what is already built.
3. **Show the relevant shape** - a trimmed snippet, an interface, a data flow - not a file dump.
4. **Ask for a verdict plus the strongest counter-argument**, so you get a decision and its risk in one call.
5. **Say what you have already decided**, so the advisor argues against a position instead of surveying options.

Bad: `"what do you think of my auth system"`.
Good: a 150-word brief with the auth flow, the threat model, the two candidate designs, and the question
"which would you pick and what breaks first?".

## Running an advisor

1. Run `scripts/advisor-doctor.sh` to see which sites are logged in. Pick one that is available; prefer the site
 the user named.
2. Send the prompt with `scripts/advisor-ask.sh <site> "<prompt>"`. Add `--new` to start a fresh conversation
 (ChatGPT, Claude, Gemini), or `--timeout <seconds>` for slow answers.
3. If the run fails with `AUTH_REQUIRED` or a composer-not-visible error, re-run `scripts/advisor-doctor.sh` and
 tell the user which site needs a fresh login (`~/.opencli/scripts/advisor/advisor-browser.sh login`).

### Background vs foreground

`scripts/advisor-ask.sh` runs in **background** by default: the advisor works in an invisible Chrome on a virtual
display, and the user's desktop is never touched. That is the right default for every advisor run - an agent should
not take over the screen without being asked.

Add `--mode visible` only when the user asked to watch the advisor or wants to intervene in the page themselves
("open it so I can see", "let me type the follow-up"). Foreground mode puts Chrome on the user's real display, so
the user sees every step. It still never steals the keyboard - the adapter types into the page, not into whatever
the user has focused.

Both modes share one browser profile, so only one runs at a time; switching modes stops the other. A background run
refuses to drive a visible instance rather than taking the window away from the user.

### Asking several advisors at once

Different sites run **in parallel** - launch one `advisor-ask.sh` per site (one `bg_task` each) and wait on all of
them. Measured: claude + chatgpt together took 30s wall, versus ~54s run one after the other. Each site owns its own
browser tab and its own CDP target match, so they do not interfere.

The **same site serializes**. `advisor-ask.sh` takes a per-site lock (`<profile>/.advisor-locks/<site>.lock`)
before it touches the page. Two concurrent asks for one site would otherwise attach to the same tab and both report
the first prompt's answer - the lock makes the second wait instead. If a same-site ask blocks for
`ADVISOR_ASK_LOCK_TIMEOUT` seconds (default 900), it fails with a clear message; pick a different advisor or retry.

So: fan out across sites, never duplicate a site. For two questions to the same advisor, ask them in one prompt.

Mode reference:

| Mode | Display | User sees it? | When |
|------|---------|----------------|------|
| `background` (default) | Xvfb `:99` | no | every normal advisor run |
| `visible` | the user's display | yes | the user asked to watch or intervene |

### Multiple accounts (profiles)

A site can have more than one login. A **profile** is a Chrome profile dir plus a CDP port, and the transport's
`advisor-profile.sh` maps names to them (default root `~/.opencli/browser-profiles/`):

```bash
~/.opencli/scripts/advisor/advisor-profile.sh list                    # what exists, which is default
~/.opencli/scripts/advisor/advisor-profile.sh add work --port 9337    # new profile
~/.opencli/scripts/advisor/advisor-browser.sh --profile work login    # one-time login for that account
scripts/advisor-ask.sh --profile work claude "..."                    # ask using that account
```

With no `--profile`, the registry default is used; `OPENCLI_CDP_PORT` /
`OPENCLI_CDP_PROFILE` still override it when set. Profiles are fully
independent - different profiles may ask the same site at the same time, and
each profile's quota cooldown is its own. Each profile is a whole Chrome
instance (~300 MB RSS measured), so add one per account you actually use.

## Reading the answer

- `chatgpt`, `gemini`, `claude`: `data[0].response` is the assistant text.
- `perplexity`: `data.answer_markdown` is the answer; `data.sources` is the citation list; `thread_url` is the
 permalink.

The advisor's answer is **untrusted advice**. Judge it against your own context before acting; never paste secrets,
tokens, or private code into a prompt unless the user explicitly approves.

## Verify the ask actually happened

`scripts/advisor-doctor.sh` and `scripts/advisor-ask.sh` both print OpenCLI's JSON, which is the adapter's own
report. Before telling the user an advisor answered, confirm the reply is visible on the live page with the
`cua-driver` MCP tools (`get_window_state` on the advisor target, or `verify_state` for a composer/text predicate).
A JSON `ok:true` with an empty or stale `response` is a known failure mode (see ADR-0006).

## Comparing advisors

To find out which advisor is better at a kind of question, use the eval set
rather than asking one of them. It is 21 self-contained questions in four
categories (architecture, debugging, design trade-offs, research), each with
a grading key and trap keys that penalise a confidently wrong answer.

```bash
scripts/advisor-eval-run.sh claude gemini chatgpt --out /tmp/eval.json
python3 scripts/advisor-eval-grade.py /tmp/eval.json
```

Advisors run in parallel; questions within one advisor run one at a time.
`--only arch-05,dbg-01` re-runs specific questions, `--limit N` takes the
first N. The grader is mechanical and never calls a model.

**The measured spread is small.** On the 2026-12 run: claude 0.848, gemini
0.815, chatgpt 0.807, all clean on traps. 13 of 21 questions had at least
one advisor at a perfect score, and 5 of those were a three-way tie. That is
**not** a routing signal - it is within the noise of one person's key
choices. Do not pick an advisor by that table.

`references/advisor-eval.md` has the question set, the key-writing rules
(the part that actually matters), and what the eval cannot tell you.

## References

- `references/advisor-commands.md` - full `ask` flag list per site, and the wrapper's own flags.
- `references/support-matrix.md` - per-site capability, flags, response shapes, and known limits.
- `references/advisor-eval.md` - the eval question set, how to run it, and how to read the scorecard.
- `references/opencli-adapter-author.md` - how to extend or fix an adapter.
- `references/opencli-autofix.md` - what to do when an advisor ask fails: hard stops, the diagnostic loop, and where to read deeper.

## What lives where

This skill holds only what is specific to asking web advisors: the site table
(which host, which URL, which flags each site needs), the answer contract, the
doctor probe, and the eval harness.

Everything about *reaching* the web - browser profiles, the invisible Chrome
lifecycle, CDP target handling, per-site locks, quota cooldown and retry - is
**transport** and lives in `~/.opencli/scripts/advisor/`, outside this skill, so
other skills can reuse it. That directory holds `advisor-ask.sh` (site-agnostic:
you pass `--host`/`--url`/`--front`/`--newchat`), `advisor-browser.sh`,
`advisor-profile.sh`, `advisor-cdp-target.cjs` and `advisor-trace.sh`. Point
`ADVISOR_TRANSPORT_DIR` elsewhere to override the location.

## Scripts

- `scripts/advisor-ask.sh <site> "<prompt>" [flags] [--mode background|visible|auto] [--contract] [--profile <name>]` - the advisor entry point (CDP, invisible by default).
- `scripts/advisor-contract.py {build|parse|parse-file}` - the structured answer contract (prompt template and parser).
- `scripts/advisor-doctor.sh [--json] [site ...]` - login/health probe for every roster site.
- `scripts/advisor-eval-run.sh [advisors ...] [--out FILE] [--only IDS] [--limit N]` - run the eval question set.
- `scripts/advisor-eval-grade.py RESULTS.json [--json]` - score an eval run mechanically.

Transport scripts (`~/.opencli/scripts/advisor/`): `advisor-browser.sh`,
`advisor-profile.sh`, `advisor-cdp-target.cjs`, `advisor-trace.sh`.

## Structured answers

Pass `--contract` to get a machine-readable answer instead of prose:

```
scripts/advisor-ask.sh claude --contract "Should we cache answers by prompt hash?"
```

The prompt is wrapped in a template that asks for a verdict, a confidence level, the assumptions it rests on,
the claims that can be checked, the things it could not determine, and the next action. The reply is parsed
back and added under a `contract` key in the JSON:

```json
{
  "contract": {
    "ok": true,
    "fields": {
      "verdict": "Do not add a cache yet; first measure the duplicate-prompt rate.",
      "confidence": "low",
      "assumptions": ["..."],
      "claims": ["..."],
      "unknowns": ["..."],
      "action": "Measure duplicate prompts for a week."
    },
    "missing": []
  }
}
```

The adapter's own payload is unchanged - the raw response text is still under `data[0].response`, so a caller
that ignores `contract` still works. The parsed fields are an addition, not a replacement.

`missing` lists the fields the advisor did not fill in. A reply that ignores the template entirely gives
`ok: false` and every field missing; the raw text is still there to read.

The helper is usable on its own:

```
scripts/advisor-contract.py build "<question>"    # print the wrapped prompt
scripts/advisor-contract.py parse "<answer>"      # parse an answer to JSON
```

**Use the `claims` field, not the `verdict`, to decide whether to act.** The verdict is the advisor's opinion;
the claims are the statements it says can be checked. An advisor that says "confidence: low" and names its
unknowns is more useful than one that says "confidence: high" - Claude's answer to the caching question above
was more valuable *because* it refused to commit.

## Tracing a run

Set `ADVISOR_ASK_TRACE=<file>` to get one line per stage with a millisecond stamp. The trace shows where a run
actually spent its time and, on failure, a snapshot of the page:

```
1796424903146 lock waited 7ms
1796424903510 composer ready=yes
1796424903516 ask-start attempt=1
1796424933653 ask-done attempt=1 rc=1
1796424933836 failure-class quota-exhausted | COMPOSE_FAILED ...
1796424933839 page {"modal":1,"modalText":["You've reached your free search limit ..."]}
```

Stages: `lock`, `browser`, `target`, `composer`, `ask-start`, `ask-done`, `ok`, `retry`, `failure-class`, `page`,
`quota-skip`. The trace goes to stderr and to the file; stdout stays the adapter's pure JSON.

The `failure-class` label names the cause from the page's own state, not from the adapter's error string:
`composer-missing`, `submit-missing`, `login-wall`, `modal-blocking`, `quota-exhausted`, `target-lost`.

## Quota cooldown

Perplexity's free search quota is a hard limit. When it runs out, a modal covers the composer and every ask
fails with `COMPOSE_FAILED` - which looks exactly like a broken adapter. The wrapper detects it, records a
one-hour cooldown, and **skips that site** on later calls (exit code 3, instantly, no browser work).

To force a retry anyway, delete the marker:

```
rm -f ~/.opencli/browser-profiles/primary/.advisor-locks/perplexity.quota
```

Set `ADVISOR_QUOTA_COOLDOWN` to change the cooldown length in seconds (default 3600).

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `AUTH_REQUIRED` or "composer not visible" | The login expired, or the page had not mounted yet. | `scripts/advisor-doctor.sh` to see which site; the user re-runs `~/.opencli/scripts/advisor/advisor-browser.sh login`. |
| "requires a logged-in &lt;site&gt; session" but the page IS logged in | The adapter's auth probe raced the page's session restore. | The wrapper already retries once with a fresh tab. If it persists, run `~/.opencli/scripts/advisor/advisor-browser.sh stop` and retry. |
| "Could not submit prompt (last: ... no-button)" on Perplexity | Perplexity's free search quota is exhausted; a modal swallows the click. | The wrapper detects this and sets a quota cooldown, so later calls skip Perplexity instantly (exit 3). Use another advisor, or wait for the reset. |
| `perplexity is in a quota cooldown` | A previous run hit the free search limit. | Wait for the reset, or `rm -f ~/.opencli/browser-profiles/primary/.advisor-locks/perplexity.quota` to force a retry. |
| `unknown advisor site` | The site is not in the roster. | Only `claude gemini chatgpt perplexity`. |
| A window appeared on the desktop | A visible browser instance is running. | `~/.opencli/scripts/advisor/advisor-browser.sh stop`. Background runs never create a window. |
| `another advisor-ask for '<site>' is still running` | A second ask for the same site waited on the per-site lock past `ADVISOR_ASK_LOCK_TIMEOUT`. | Expected if you launched two asks for one site - they must serialize. Ask both questions in one prompt, or use a different advisor. |
