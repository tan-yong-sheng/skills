#!/usr/bin/env bash
# Report login/health status for every web-advisor site.
#
# Each site exposes `whoami` (or `status`); this runs them and prints a compact
# table so an agent can pick a candidate advisor instead of discovering failures
# one at a time. Read-only - never sends a prompt.
#
# IMPORTANT: this is a LOGIN probe, not an `ask` test. A site can be logged in
# and still fail `ask` (e.g. grok's adapter times out, NotebookLM's RPC drifted).
# Treat "yes" as "worth trying", then confirm with a cheap `ask` before relying
# on it. See references/support-matrix.md for the last live-tested `ask` result.
#
# The probes run over the shared CDP browser layer in ~/.opencli, so they
# never create a window on the user's desktop. That layer is transport, not
# skill: it lives outside this directory and is found via ADVISOR_TRANSPORT_DIR
# or the default ~/.opencli/scripts/advisor.
#
# Usage: advisor-doctor.sh [--json] [site ...]

set -uo pipefail

export PATH="$HOME/.nvm/versions/node/v24.18.1/bin:$PATH"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRANSPORT="${ADVISOR_TRANSPORT_DIR:-$HOME/.opencli/scripts/advisor}"
BROWSER_SH="$TRANSPORT/advisor-browser.sh"
TARGET_SH="$TRANSPORT/advisor-cdp-target.cjs"
PROFILE_SH="$TRANSPORT/advisor-profile.sh"

SITES="chatgpt gemini perplexity claude"
JSON=0
ARGS=()
for a in "$@"; do
 case "$a" in --json) JSON=1 ;; *) ARGS+=("$a") ;; esac
done
if [ ${#ARGS[@]} -gt 0 ]; then SITES="${ARGS[*]}"; fi

# Resolve the profile (registry default unless overridden) so the port and
# profile dir match whatever the ask path would use.
if [ -f "$PROFILE_SH" ]; then
 . "$PROFILE_SH" 2>/dev/null || true
 advisor_profile_resolve "${ADVISOR_PROFILE:-}" 2>/dev/null || true
fi
PORT="${OPENCLI_CDP_PORT:-9336}"
ENDPOINT="http://127.0.0.1:${PORT}"

# host and CDP target substring per site
host_for() {
 case "$1" in
 chatgpt) echo "chatgpt.com" ;;
 gemini) echo "gemini.google.com" ;;
 perplexity) echo "perplexity.ai" ;;
 claude) echo "claude.ai" ;;
    *) echo "" ;;
 esac
}
sub_for() {
 case "$1" in
 chatgpt) echo "chatgpt.com" ;;
 gemini) echo "gemini.google.com" ;;
 perplexity) echo "perplexity.ai" ;;
 claude) echo "claude.ai" ;;
    *) echo "" ;;
 esac
}

# Bring the invisible browser up once; fail loudly if it cannot.
if ! "$BROWSER_SH" ensure 2>/dev/null; then
 if [ "$JSON" = 1 ]; then
 printf '{"ok":false,"error":"advisor browser unavailable"}\n'
 else
 printf 'advisor browser unavailable (run ~/.opencli/scripts/advisor/advisor-browser.sh start)\n' >&2
 fi
 exit 1
fi

probe() {
 local site="$1" cmd="$2"
 local host sub
 host="$(host_for "$site")"
 sub="$(sub_for "$site")"
 [ -z "$host" ] && { printf '%s\t%s\n' "$site" ""; return; }

  # One target per site, so the probe never attaches to a half-loaded page.
 local tid
 tid="$(node "$TARGET_SH" pick "$host" 2>/dev/null || true)"
 if [ -z "$tid" ]; then
 tid="$(curl -sf --max-time 5 -X PUT "$ENDPOINT/json/new?$(python3 -c 'import urllib.parse,sys; print(urllib.parse.quote("https://" + sys.argv[1] + "/", safe=""))' "$host")" \
      | python3 -c 'import json,sys
try: print(json.load(sys.stdin).get("id",""))
except Exception: pass' 2>/dev/null || true)"
 fi
 [ -z "$tid" ] && { printf '%s\t%s\n' "$site" ""; return; }

 for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
 [ "$(node "$TARGET_SH" ready "$tid" 2>/dev/null || echo no)" = "yes" ] && break
 sleep 0.5
 done

 export OPENCLI_CDP_ENDPOINT="$ENDPOINT"
 export OPENCLI_CDP_TARGET="$sub"
 unset OPENCLI_WINDOW

 local out
 out="$(opencli "$site" "$cmd" 2>/dev/null)" || out=""
 if [ -z "$out" ]; then
 out="$(opencli "$site" status 2>/dev/null)" || out=""
 fi
 printf '%s\t%s\n' "$site" "$out"
}

if [ "$JSON" = 1 ]; then
 printf '{"advisors":['
 first=1
 for s in $SITES; do
 [ $first = 1 ] || printf ','
 first=0
 raw="$(probe "$s" whoami)"
 site="${raw%%	*}"; body="${raw#*	}"
 ok=$(printf '%s' "$body" | python3 -c 'import json,sys
try:
 d=json.load(sys.stdin)
 print("yes" if d.get("ok") else "no")
except Exception: print("no")' 2>/dev/null)
 printf '{"site":"%s","ok":%s,"raw":%s}' "$site" \
      "$([ "$ok" = yes ] && echo true || echo false)" \
      "$(printf '%s' "$body" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))' 2>/dev/null)"
 done
 printf ']}\n'
 exit 0
fi

printf '%-12s %-8s %s\n' SITE OK DETAIL
printf '%-12s %-8s %s\n' ---- -- ------
for s in $SITES; do
 raw="$(probe "$s" whoami)"
 site="${raw%%	*}"; body="${raw#*	}"
 summary="$(printf '%s' "$body" | python3 -c 'import json,sys
try:
 d=json.load(sys.stdin)
 if not d.get("ok"):
 e=d.get("error",{}); print("ERR "+str(e.get("code","?"))); raise SystemExit
 data=d.get("data") or []
 if isinstance(data,list) and data:
 row=data[0]
 if isinstance(row,dict):
 print(str(row.get("name") or row.get("user_id") or row.get("User") or row.get("Value") or "ok"))
 else: print(str(row)[:40])
 else: print("ok")
except SystemExit: pass
except Exception as e: print("parse-error")' 2>/dev/null)"
 ok="no"
 printf '%s' "$body" | grep -q '"ok":true' && ok="yes"
 printf '%-12s %-8s %s\n' "$site" "$ok" "$summary"
done
