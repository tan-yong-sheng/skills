# Advisor command reference

Live-verified against `opencli 2.0.3` on 2026-12-06.

## Preferred entry point: `scripts/advisor-ask.sh`

Every advisor call should go through the skill's wrapper, not bare `opencli`:

```
scripts/advisor-ask.sh <site> "<prompt>" [opencli ask flags...] [--mode background|visible|auto]
```

The wrapper routes OpenCLI through the CDP browser layer (`OPENCLI_CDP_ENDPOINT` + `OPENCLI_CDP_TARGET`), so the
run happens in an invisible Chrome on a virtual display. Bare `opencli <site> ask` uses the extension path and
creates a real window that steals focus.

### Wrapper-only flags

| Flag | Effect |
|------|--------|
| `--mode background` | Default. Invisible Chrome on Xvfb; the user's desktop is untouched. |
| `--mode visible` | Chrome on the user's real display, so the user can watch the advisor work. Opt-in only: it takes over the screen. |
| `--mode auto` | Prefer background; fall back to visible only if background cannot start. |

`--mode` is stripped before `opencli` sees it, so it never collides with an adapter flag.

### Visibility modes, in one place

| Mode | Display | User sees the advisor? | Use when |
|------|---------|------------------------|----------|
| `background` (default) | Xvfb `:99` | no | every normal advisor run |
| `visible` | the inherited `DISPLAY` | yes, and can type into the page | the user asked to watch, or wants to intervene mid-run |

Both modes share one Chrome profile (`~/.opencli/cdp-profile`), so only one can run at a time; switching modes
stops the other. The visible instance writes a marker file while it runs, and `advisor-ask.sh --mode background`
refuses to drive a visible window - it will not yank a window the user is using.

Manage the browser directly with `scripts/advisor-browser.sh {start|login|stop|restart|status|ensure|ensure-visible}`.

## Asking several advisors at once

Fan out across **different** sites - one `advisor-ask.sh` per site, one `bg_task` each:

```bash
./scripts/advisor-ask.sh claude "$(cat brief.md)" --timeout 300 > /tmp/a-claude.json 2>/tmp/a-claude.err &
./scripts/advisor-ask.sh chatgpt "$(cat brief.md)" --timeout 300 > /tmp/a-chatgpt.json 2>/tmp/a-chatgpt.err &
wait
```

Measured 30s wall for claude + chatgpt together, versus ~54s sequential. Each site owns its own tab and its own
`OPENCLI_CDP_TARGET` substring match, so they do not collide.

**Never run two asks for the same site in parallel.** The wrapper takes a per-site lock
(`~/.opencli/cdp-profile/.advisor-locks/<site>.lock`) for the whole run, so the second ask waits and then proceeds.
Without that lock both would attach to the same tab and both would report the first prompt's answer. Two questions
for one advisor belong in a single prompt.

`ADVISOR_ASK_LOCK_TIMEOUT` (seconds, default 900) caps the wait; on expiry the run fails with
`another advisor-ask for '<site>' is still running`.

## Common flags (browser-backed commands)

| Flag / env | Effect |
|------------|--------|
| `--window foreground\|background` | Automation window placement. **Adapters already default to `background`**; `opencli browser *` page commands default to `foreground`. |
| `OPENCLI_WINDOW` | Same as `--window`, but as a process-wide default. |
| `--site-session ephemeral\|persistent` | Tab lease lifecycle. Advisor sites are `persistent` (reuse one tab). `ephemeral` releases the tab when the command finishes. |
| `OPENCLI_CLOSE_OWNED_TAB=1` | Close the owned tab when a command finishes. |
| `--timeout <sec>` | Per-command runtime cap. Raise it for slow models. |

**Window mode matters for GUI interference.** Adapters default to `background`, so they do not steal focus or
race your mouse. If you ever see an automation window pop up, you (or a wrapper) passed `--window foreground`.
Note the caveat from the docs: *native* click/key/hover require `document.visibilityState === 'visible'` - a
minimized or fully occluded window fails with `COMMAND_EXEC`. A background **window** (not minimized) is still
`visible`, which is why `--window background` works for every advisor tested here.

### Verified 2026-12-04 (live, window inspection)

Every `ask` for all four advisors ran inside the minimized automation window
(`window state: minimized`), and the user's foreground window never lost focus:

| Advisor | Automation window | Foreground window |
|---------|-------------------|------------------|
| `chatgpt` | minimized | untouched, kept focus |
| `gemini` | minimized | untouched, kept focus |
| `claude` | minimized | untouched, kept focus |
| `perplexity` | minimized | untouched, kept focus |

**To be certain a run never grabs the GUI**, pass `--window background` explicitly on every `ask`.
This is belt-and-braces (the default is already background) but it overrides an inherited
`OPENCLI_WINDOW=foreground` from a parent shell.

**What *does* pop a window to the foreground:** the `login` commands. The shared site-auth helper
(`~/.opencli/clis/_shared/site-auth.js`) sets `defaultWindowMode: 'foreground'` for `login`, because it must
show the user the page to sign in. `login` is interactive by design - run it deliberately, not as part of a
normal advisor call. Everything else (`ask`, `read`, `status`, `whoami`, `history`, `detail`) stays background.

## chatgpt - works [ok]

```
opencli chatgpt ask <prompt> [options]
  --timeout <sec> default 120
  --new <bool> start a new chat first default false
  --conversation <id|url> continue an existing chat (/c/<id>)
  --project <id|url> start inside a project (/g/g-p-<id>)
  --wait <bool> wait for response default true
  --deep-research <bool> Deep Research mode default false
  --web-search <bool> web search default false
```

Response: `data[0].response`, `data[0].conversationId`, `data[0].conversationUrl`.
Also: `ask-file <prompt> --file <path>` (attach local files), `image`, `deep-research-result`, `model`,
`project-list`, `project-file-add`, `history`, `detail <id>`, `read`, `new`, `send`, `status`, `whoami`, `login`.

## gemini - works [ok]

```
opencli gemini ask <prompt> [options]
  --model <m> e.g. "2.5-flash"; list via `opencli gemini models`
  --timeout <sec> default 60 - raise to 180 for long answers
  --new <bool> default false
  --thinking <lvl> standard | extended
```

Response: `data[0].response`.
Also: `deep-research <prompt>`, `deep-research-result`, `image <prompt>`, `models`, `history`, `detail`, `read`,
`new`, `send`, `status`, `whoami`, `login`.

## claude - works [ok] (locally patched)

```
opencli claude ask <prompt> [options]
  --timeout <sec> default 120
  --new <bool> start a new chat first
  --model <m> sonnet | opus | haiku (model picker only exists on the new-chat page)
  --think <bool> enable Adaptive thinking
  --file <path> attach a file
```

Response: `data[0].response`.
Also: `read` (current chat turns), `detail`, `history`, `new`, `send`, `status`, `whoami`, `login`.

The builtin adapter was broken (`EMPTY_RESULT`, upstream issue #2874); the local fix lives with the adapter in
`~/.opencli/clis/claude/`. If `ask` ever returns `EMPTY_RESULT`, see
`~/.opencli/docs/notes/web-advisors-browser-faults.md` before retrying - the usual cause is the browser layer,
not the model.

## perplexity - works [ok] (third-party adapter, not bundled)

```
opencli perplexity ask <prompt> [options]
  --mode <search|deep_research> default search
  --timeout <sec> default 90
  --new <bool>
  --incognito <bool>
  --requireSources <bool> default true
  --output <file> write the JSON envelope to a file
```

Response: `data.answer_markdown`, `data.sources[]`, `data.thread_url`.
Also: `auth`, `new`, `status`.

## Broken / out of scope

| Site | Status |
|------|--------|
| `grok` | `cdp_timeout` / free-tier quota - see support-matrix |
| `qwen` | excluded by owner decision (strict rate limits) |
| `deepseek`, `yuanbao`, `doubao` | excluded by owner decision - see support-matrix |
| `zai` | excluded by owner decision (free tier repeatedly reports "model at capacity") |
| `notebooklm` | no `ask` command; corpus tool only |
