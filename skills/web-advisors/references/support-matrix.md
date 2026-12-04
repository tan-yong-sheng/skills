# Advisor support matrix - verified 2026-12-06

Live-tested against `opencli 2.0.3` on this machine over the **CDP browser layer** (invisible Chrome on Xvfb,
profile `~/.opencli/cdp-profile`). "Works" means a real `ask` returned a real answer. "Broken" means a real
`ask` failed with the quoted error.

Run `scripts/advisor-doctor.sh` for a live login probe across all sites (it is a *login* probe, not an `ask`
test - a logged-in site can still fail `ask`).

## Tier 1 - works, use them

| Site | `ask` result | Login | Notes |
|------|--------------|-------|-------|
| `chatgpt` | [ok] `{"response":"OK"}` in ~28s | Yes | `--new --conversation --web-search --deep-research`, `ask-file` for attachments, `--model` |
| `gemini` | [ok] full answer in ~20s | Yes | `--model`, `--thinking standard\|extended`, `deep-research`, `image`, `models` |
| `claude` | [ok] stable after local patch (10/10) | Yes | **Locally patched** - see "Claude fix" below. `--new --model --think --file`, `read`, `detail`, `history` |
| `perplexity` | [ok] cited answer in ~17-20s | Yes | **Third-party plugin**, not built-in. `--mode search\|deep_research`, `--incognito`, returns `answer_markdown` + `sources` + `thread_url`. **Free-tier search quota is small** - see "Perplexity quota" below. |

### Perplexity install (not bundled)

```bash
mkdir -p ~/.opencli/clis/perplexity
# adapter files from https://github.com/fedotdev/OCplugin-perplexity (adapter/perplexity/*.js)
opencli perplexity status   # {"ok":true,"signed_in":true}
```

The upstream `opencli-plugin-perplexity` does not exist; `fedotdev/OCplugin-perplexity` is the working adapter
(`ask`, `auth`, `new`, `status`). It is an OpenCode plugin wrapper, but the adapter half works standalone in
`~/.opencli/clis/perplexity/`.

### Perplexity quota (confirmed 2026-12-06)

Perplexity's free tier has a **small search quota**. When it runs out, the page shows a modal:

```
You've reached your free search limit
Your access will reset in a few hours. Upgrade to Perplexity Pro for unlimited free search limits.
```

The adapter then fails with `COMPOSE_FAILED: Could not submit prompt (last: clicked:button[aria-label="Submit"], 16 polls)`.
The modal's overlay (`div.fixed.inset-0.bg-black/50`) swallows the click, so the adapter's "did submission
start?" check never sees a URL change and it reports a UI change that did not happen.

**This is an account limit, not an adapter bug.** Nothing in the scripts fixes it. When it appears: switch to
another advisor, or wait for the reset. The local adapter patch in `clis/perplexity/utils.js` (submit detection now
also accepts the `/session/` URL that Perplexity's current layout uses) is a real fix for a *separate* drift, but
it cannot bypass the quota.

## Tier 2 - adapter present, currently broken

| Site | Error | Diagnosis |
|------|-------|-----------|
| `grok` | `cdp_timeout` then `COMMAND_EXEC` "submit button was clicked but no new user turn appeared" | **Free-tier quota exhausted, not an adapter bug.** The message sends, but Grok renders a "Free tier limit reached / Try again later or upgrade" notice and never produces a turn. Verified via trace screenshot 2026-12-04. Skipped by owner decision - no adapter patch can fix an account quota. |
| `deepseek` | `AUTH_REQUIRED` | Not logged in. |
| `yuanbao` | `AUTH_REQUIRED` | Not logged in. |
| `doubao` | region/availability error | Adapter present but the site refuses this region. |
| `qwen` | guest mode works, but the free tier is rate-limited | Excluded by owner decision 2026-12-04 - too aggressive for repeated advisor calls. |
| `zai` (chat.z.ai) | intermittent: `Z.ai reports the model is at capacity (peak hours)` | Excluded by owner decision 2026-12-04. A local adapter was built and verified to send prompts correctly, but the free tier rejected most requests at capacity and intermittently raised a slider CAPTCHA, so a successful `ask` could not be relied on. |

> **Scope note:** `deepseek`, `yuanbao`, `doubao`, `qwen` and `zai` are intentionally excluded from this
> skill's advisor roster (owner decision 2026-12-04). Their adapters exist in opencli but are not
> recommended here.

## CDP-layer quirks (all sites)

The CDP path (`CDPBridge`) differs from the extension path in ways that affect the adapters. These are the
findings from live runs on 2026-12-06.

| Quirk | Effect | Handling |
|-------|--------|----------|
| `nativeKeyPress` / `nativeClick` check `document.visibilityState` | Native input is refused when the page is not visible. `nativeType` (`Input.insertText`) has no such check and works. | Perplexity's incognito toggle (`Ctrl+;`) can never work under CDP. `scripts/advisor-ask.sh` injects `--incognito=false` for that site. |
| `tabs()` returns `[]` and `selectTab` is a no-op | Adapters that enumerate tabs degrade. Perplexity logs `closeTab(#2): no perplexity tab found among 0 tab(s)` - harmless. | Tolerated; the ask still succeeds. |
| `OPENCLI_CDP_TARGET` matches by SUBSTRING over title + url | Two live tabs for one site make target selection ambiguous, and the adapter can attach to a half-loaded page ("composer not visible"). | `scripts/advisor-cdp-target.cjs pick <host>` keeps exactly one tab per host, and the retry path prunes siblings again after opening a fresh tab. |
| Pages still loading have no composer | `ask` fails with "composer not visible" while the page is still mounting. | The wrapper polls for a visible composer AND a visible submit button before running the adapter. |
| An aged tab degrades | Perplexity's reused thread accumulates old answers and its submit button stops responding. | The retry path closes the tab and opens a fresh one instead of reloading. |
| Transient auth probe races the page's own session restore | `ask` reports "requires a logged-in session" even though the page IS logged in. | The wrapper retries once with a fresh tab. |

### The wrapper's retry (bounded, 2 attempts)

`scripts/advisor-ask.sh` retries once on failure. On the retry it closes the tab, opens a fresh one for the site,
prunes sibling tabs, and waits for the composer and submit button again. Two transient failures clear this way:

- "ask returned no data" - the page was still settling.
- "requires a logged-in &lt;site&gt; session" - the adapter's auth probe raced the page's session restore.

A genuine auth failure (login really expired) also fails the retry, so the retry costs one extra run and produces
no false positives. Tune with `ADVISOR_ASK_RETRIES` (default 2).

**What the retry cannot fix:** an account quota. See "Perplexity quota" above.

## Claude - local fix (upstream issue #2874)

`opencli adapter eject claude` copied the adapter to `~/.opencli/clis/claude/` (user CLIs shadow built-ins).
Two bugs were fixed there:

1. **Extraction (`EMPTY_RESULT`)** - assistant turns are `article[data-perf-row="assistant"]` containing
 `[data-testid="assistant-message"]` with `.prose > .standard-markdown` inside. The builtin only matched
 `.font-claude-response`, which no longer exists. `utils.js` now uses
 `MESSAGE_SELECTOR = '[data-testid="assistant-message"], .font-claude-response'` and
 `ASSISTANT_TEXT_SELECTOR = '.prose, .standard-markdown'`, and the send button prefers the
 locale-independent `button[data-testid="chat-input-send"]`.
2. **Typing race (`--new`)** - the composer mounts before the SPA finishes hydrating, so `nativeType` dropped
 characters (a real run turned `Reply with exactly: TR_1` into just `e`). `sendMessage` now verifies the
 prompt tail landed and falls back to `execCommand('insertText')`, and `ask.js` adds a 2 s settle after
 `--new`. Verified 10/10 `--new` runs clean afterwards.

Revert with `opencli adapter reset claude` (restores the broken builtin).

## NotebookLM - corpus tool, not an advisor

`opencli notebooklm` has ~20 commands (`add-source`, `source-list`, `notes`, `audio`, `slides`, ...) but **no
`ask`**. It is a source-grounded notebook, not a chat advisor. Multimodal ingest works (`add-source --url
<youtube>` succeeded); reads currently fail with `NOTEBOOKLM_UNAVAILABLE` (upstream RPC drift).
