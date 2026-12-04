# Debugging and repairing OpenCLI adapters

Use this when an `opencli <site> <command>` fails and you need to find out whether it is an adapter bug, a login
problem, or an environment problem - and fix the adapter when it is one.

The upstream project ships a full auto-repair workflow at
`https://github.com/jackwener/OpenCLI/blob/main/skills/opencli-autofix/SKILL.md`. This file is the practical,
hands-on companion: the commands, the error codes, the trace layout, and the failure patterns we have actually
hit. Read upstream for the formal repair protocol; use this for the day-to-day loop.

## Hard stops - do not patch code for these

| Error | Exit | What it means | What to do |
|-------|------|---------------|------------|
| `AUTH_REQUIRED` | 77 | Not logged in on the site | Tell the user to log in in Chrome. **Never** automate login or captcha. |
| `BROWSER_CONNECT` | 69 | Extension not connected / no browser | Run `opencli doctor`; if no browser is running, launch one (see `scripts/ensure-browser.sh`). |
| CAPTCHA / rate limit | varies | Site is challenging you | Stop. Not an adapter bug. |
| `ARGUMENT` / `CONFIG` | varies | Bad flags or config | Fix the invocation, not the adapter. |

## The diagnostic loop

```bash
# 0. Health first
opencli doctor

# 1. Reproduce WITH a trace (essential - do not skip)
opencli <site> <command> [args] --trace retain-on-failure

# 2. Read the trace summary the error points you to
cat <trace.summaryPath>          # or ~/.opencli/profiles/default/traces/<id>/summary.md

# 3. Inspect artifacts
ls <trace.dir>/screenshots/      # what did the page actually look like?
cat <trace.dir>/console.jsonl    # page JS errors
cat <trace.dir>/network.jsonl    # did the API call fire? what did it return?

# 4. Explore the LIVE page (this is how you find the new selector)
opencli browser open "https://<site>/" --session debug --window background
opencli browser eval "document.querySelectorAll('...').length" --session debug
opencli browser state --session debug
opencli browser find --role button --name "Send" --session debug

# 5. Patch the adapter (see "Where adapters live")

# 6. Verify
opencli <site> <command> [args]

# 7. Only after a verified fix: consider an upstream issue (ask the user first)
```

**Retry budget:** 3 diagnose -> fix -> retry rounds per failure. If the same error persists, the diagnosis is wrong.

## Reading a trace

A failed command prints a `trace` block on stderr with `summaryPath`, `dir`, `receiptPath`. The summary front
matter is the fast path:

```yaml
---
schemaVersion: 1
status: failure
site: "claude"
command: "claude/ask"
adapterSourcePath: "/home/.../.opencli/clis/claude/ask.js"   # <-- patch THIS file
errorCode: "EMPTY_RESULT"
errorMessage: "claude ask returned no data"
---
```

`adapterSourcePath` is authoritative - it tells you whether the running adapter is a built-in or a user override.
Patch only that file.

Artifacts in the trace dir: `summary.md` (start here), `receipt.json`, `trace.jsonl`, `network.jsonl`,
`console.jsonl`, `state/`, `screenshots/`.

## Error codes we have actually seen

| Code | Real example | Root cause | Fix |
|------|--------------|-----------|-----|
| `EMPTY_RESULT` | `claude ask` returned no data, but the screenshot showed the answer rendered | Selector matched nothing | Update `MESSAGE_SELECTOR` / text selector to the current DOM |
| `EMPTY_RESULT` | prompt arrived as just `"e"` | `nativeType` raced SPA hydration after `--new` | Verify typed text landed; fall back to `insertText`; add a settle |
| `AUTH_REQUIRED` | `access_token cookie missing` | the site stores tokens in **localStorage**, not cookies | Read `localStorage.getItem('access_token')` instead of `getCookies` |
| `cdp_timeout` | `grok ask` - "submit button was clicked but no new user turn appeared" | Page-level turn detection, not a selector | Not fixed; treat grok as unavailable |
| `unknown_command` | `opencli mysite-ai ...` | `site:` is hardcoded in each command file, not the directory name | The site name comes from `cli({ site: '...' })`, not the folder |
| `SESSION_BUSY` | concurrent runs on the same persistent site session | One tab, one lease | Serialize, or use `--site-session ephemeral` |
| `COMMAND_EXEC` | native input on a hidden page | `document.visibilityState !== 'visible'` (minimized/occluded) | Restore/uncover the window; do not replay as synthetic events |

## Where adapters live (and how overrides work)

```text
Built-ins : ~/.nvm/.../lib/node_modules/@jackwener/opencli/clis/<site>/
User copy : ~/.opencli/clis/<site>/          # shadows the built-in of the SAME site name
```

- `opencli adapter eject <site>` copies a built-in into `~/.opencli/clis/<site>/` so you can patch it.
- `opencli adapter reset <site>` restores the built-in.
- `opencli adapter status` lists active shadows.
- **The site name is NOT the directory name.** Each command file calls `cli({ site: 'mysite', ... })`. A folder
 named `mysite-ai/` whose files still say `site: 'mysite'` will register as `mysite` and shadow the built-in.
- Per-site files are plain JS modules; `_`-prefixed files (e.g. `_utils.js`) are shared helpers, not commands.

## Finding the right selector

Most adapter bugs are selector drift. The loop:

1. Open the page: `opencli browser open "<url>" --session debug --window background`
2. Dump interactive elements: `opencli browser state --session debug`
3. Probe a candidate: `opencli browser eval "document.querySelectorAll('<sel>').length" --session debug`
4. Compare both roles: many sites render user and assistant turns differently. Claude uses
 `article[data-perf-row="assistant"]` > `[data-testid="assistant-message"]` > `.prose > .standard-markdown`;
 the old `.font-claude-response` class is gone.

**Prefer stable hooks over cosmetics:** `data-testid`, `data-perf-row`, `role`, `aria-label`. Avoid locale-
dependent text (aria-labels are translated - "Send message" becomes "Envoyer le message").

## Common failure patterns (and the fix shape)

**1. Extraction returns nothing (`EMPTY_RESULT`) but the screenshot shows the answer.**
The selector list is stale. Fix `MESSAGE_SELECTOR` and the inner text selector. Verify by reading the live DOM.

**2. The prompt arrives garbled or truncated.**
Typing raced page hydration. After `nativeType`, read the composer back and check the prompt tail is present;
if not, clear and `execCommand('insertText', ...)`. Add a short settle after `--new` navigation.

**3. Auth check passes on one domain and fails on another.**
The same app can be deployed twice (two domains) and store tokens differently - localStorage vs cookies,
different avatar CDN hosts. Make the check accept both, or branch on the domain.

**4. `cdp_timeout` / turn never observed.**
The adapter waits for a DOM signal that no longer appears. This is the hardest class - you may need to switch from
DOM polling to a network/API signal. If you cannot find one quickly, mark the site unavailable rather than ship a
flaky adapter.

**5. First call after `opencli daemon restart` fails, then works.**
Not an adapter bug - the extension is still reconnecting. Wait for `opencli doctor` to report
`extensionConnected: true`, or just retry.

## Patching rules

1. **Minimal change** - fix the broken selector/logic, do not refactor.
2. **Keep the output contract** - `columns` and return shape must stay compatible with callers.
3. **`@jackwener/opencli/*` imports only** - no new third-party packages.
4. **Never loosen test fixtures to silence a failure.** A failing fixture means the output is wrong.
5. **Test after patching**, ideally several times - single runs hide races.
6. **File upstream only after a verified fix**, and ask the user first. Note if an issue already exists
 (e.g. claude/ask is upstream issue #2874) to avoid a duplicate.

## Cheat sheet

```bash
opencli doctor                                   # daemon + extension + shadows
opencli adapter status                           # which built-ins are overridden
opencli adapter eject <site>                     # copy built-in to ~/.opencli/clis/<site>/
opencli adapter reset <site>                     # restore built-in
opencli <site> <cmd> --trace retain-on-failure   # capture a repair trace
opencli browser open <url> --session debug --window background
opencli browser eval "<js>" --session debug
opencli browser state --session debug
opencli daemon restart                           # after editing adapters / if extension is stale
```
