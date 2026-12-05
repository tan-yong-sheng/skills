# Advisor support matrix

Verified 2026-12-06 (claude, gemini, chatgpt re-verified 2026-12-07).
"Works" means a real `ask` returned a real answer. "Broken" means a real
`ask` failed.

Run `scripts/advisor-doctor.sh` for a live login probe across all sites. It
is a *login* probe, not an `ask` test - a logged-in site can still fail
`ask`.

## The roster

| Site | `ask` result | Login | Flags and shape |
|------|--------------|-------|-----------------|
| `chatgpt` | [ok] ~30s | Yes | `--new --conversation --web-search --deep-research`, `--model`, `ask-file` for attachments. Returns `response` + `conversationId` + `conversationUrl`. |
| `gemini` | [ok] ~12s | Yes | `--model`, `--thinking standard\|extended`, `deep-research`, `image`, `models`. Returns `response`. |
| `claude` | [ok] ~10s | Yes | `--new --model --think --file`, plus `read`, `detail`, `history`. Returns `response`. |
| `perplexity` | [ok] ~15s | Yes | `--mode search\|deep_research`, `--incognito`. Returns `answer_markdown` + `sources` + `thread_url`. |

Every ask is independent: the wrapper starts a fresh conversation, so a long
advisor thread cannot fill up and poison the next question.

## Known limits

- **perplexity's free search quota is small.** When it runs out, the ask
  fails with `QUOTA_EXHAUSTED` and the wrapper puts the site in a cooldown
  and skips it until the cooldown expires. This is an account limit, not a
  bug - use another advisor until it resets.
- **an ask that returns no answer is usually the browser layer, not the
  model.** See
  `~/.opencli/docs/notes/web-advisors-browser-faults.md` for the failure
  modes and what to check.

## Out of scope

`deepseek`, `yuanbao`, `doubao`, `qwen` and `zai` are intentionally excluded
from this skill's advisor roster (owner decision 2026-12-04). Their adapters
exist in opencli but are not recommended here.

`notebooklm` is a corpus tool, not an advisor: it has ~20 commands
(`add-source`, `source-list`, `notes`, `audio`, `slides`, ...) but **no
`ask`**. Multimodal ingest works (`add-source --url <youtube>` succeeded);
reads currently fail with `NOTEBOOKLM_UNAVAILABLE` (upstream RPC drift).

## Where the transport details live

Adapter patches, the CDP-layer quirk table, the wrapper's retry behaviour and
the perplexity install instructions are not skill documentation - they
describe the OpenCLI browser layer and are maintained with it:

- `~/.opencli/docs/notes/web-advisors-browser-faults.md` - the failures that
  look like an unhelpful model
- `~/.opencli/docs/adr/` - the CDP browser layer decision
- `~/.opencli/docs/notes/web-advisors-next.md` - what the advisors agreed to
  build next
