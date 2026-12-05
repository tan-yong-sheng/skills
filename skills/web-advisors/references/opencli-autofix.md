# When an advisor ask fails

Use this when an advisor ask returns no answer, an empty result, or a quota
error, and you need to decide whether it is the skill, the browser layer, or
the site.

## Hard stops - do not work around these

| Error | What it means | What to do |
|-------|---------------|------------|
| `AUTH_REQUIRED` | Not logged in on the site | Ask the user to log in. **Never** automate a login or a captcha. |
| `BROWSER_CONNECT` | No browser connected | Start the advisor browser (`~/.opencli/scripts/advisor/advisor-browser.sh ensure`). |
| `QUOTA_EXHAUSTED` | The account hit a free-tier limit | Wait for it to reset, or use a different advisor. Not a bug. |
| CAPTCHA / rate limit | The site is challenging you | Stop. Not an adapter bug. |
| `ARGUMENT` / `CONFIG` | Bad flags or config | Fix the invocation, not the code. |

A quota wall is not a failure to fix. Do not retry it into the ground.

## The advisor that returns nothing

The common case: the ask submitted, the server finished the turn, and the
result was empty. This is usually the browser layer, not the model.

Check, in this order:

1. `node ~/.opencli/scripts/advisor/advisor-cdp-target.cjs diagnose <targetId>` - is the
   composer there? the submit button? is a modal blocking? how long is the
   body text?
2. If the ask returned an empty result, read
   `~/.opencli/docs/notes/web-advisors-browser-faults.md`. It covers the
   three known causes and how to tell them apart.

## Deeper adapter debugging

If the failure is in the adapter itself - a selector that stopped matching,
a new UI flow - the repair guide lives with the adapters:

    ~/.opencli/docs/notes/opencli-adapter-repair.md

It covers the diagnostic loop, the trace layout, error codes, selector
discovery, the patching rules and the hard stops. The upstream project
also ships a formal auto-repair workflow:
https://github.com/jackwener/OpenCLI/blob/main/skills/opencli-autofix/SKILL.md

## Repair rules

- Only patch files under `~/.opencli/clis/<site>/` (the local shadows).
  Never edit the installed package under
  `~/.nvm/versions/node/*/lib/node_modules/@jackwener/opencli/`.
- Fix the cause, not the symptom. If the selector moved, find the new one.
- Max 3 repair rounds on one failure. If it still fails, report it instead
  of looping.
- File an upstream issue only after the fix is verified working, and ask
  the user first.
