#!/usr/bin/env bash
# Ask one web advisor (ChatGPT, Gemini, Claude, Kimi, Perplexity) over OpenCLI's
# CDP browser layer, without ever touching the user's desktop.
#
# Why not `opencli <site> ask` directly: the default BrowserBridge path drives
# the OpenCLI Chrome extension, which creates a real window. Even with
# --window background the window manager stacks it on top, and the extension
# creates its tab with active:true, so the run steals focus and covers the
# desktop. This wrapper routes OpenCLI through CDPBridge
# (OPENCLI_CDP_ENDPOINT), which talks DevTools Protocol straight to a page
# target in an invisible Chrome on a virtual X display. No window is ever
# created on the user's display.
#
# Usage:
# advisor-ask.sh <site> "<prompt>" [opencli ask flags...]
# advisor-ask.sh <site> "<prompt>" --new
# advisor-ask.sh <site> "<prompt>" --timeout 180
#
# Visibility modes (the wrapper flag is stripped before opencli sees it):
#   --mode background (default) invisible Chrome on a virtual display; the
# user's desktop is untouched.
#   --mode visible Chrome on the user's real display, so the
# user can watch the advisor work. Opt-in:
# it takes over the screen, so only use it when
# the user asked to see it.
#   --mode auto visible if the user is already logged into the
# site's page, else background. Heavier; rarely
# needed.
#
# Examples:
# advisor-ask.sh claude "Should we use A or B? Here is the shape: ..."
# advisor-ask.sh perplexity "What do people say about X?"
# advisor-ask.sh chatgpt "Review this API design" --new --timeout 180
# advisor-ask.sh claude "Explain this traceback" --mode visible
#
# One-time setup (per machine):
# scripts/advisor-browser.sh login
# That opens a visible Chrome window with the advisor sites so the user can log
# in once. Every later run is invisible.
#
# Output: the adapter's own JSON on stdout, unchanged. The exit code is
# OpenCLI's. Per-site response shapes differ (claude/chatgpt/gemini ->
# data[0].response, perplexity -> data.answer_markdown); see
# references/advisor-commands.md.
#
# Verification (ADR-0006): the JSON is the adapter's report, not proof that the
# reply is on screen. When the answer matters, confirm it against the live
# page with the cua-driver MCP tools.

set -uo pipefail

export PATH="$HOME/.nvm/versions/node/v24.18.1/bin:$PATH"

log() { printf '[advisor-ask] %s\n' "$*" >&2; }

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BROWSER_SH="$HERE/advisor-browser.sh"
TARGET_SH="$HERE/advisor-cdp-target.cjs"
PROFILE_SH="$HERE/advisor-profile.sh"

# Lifecycle trace, quota cooldown, and failure classification live in
# advisor-trace.sh so this file stays readable and under the size gate.
. "$HERE/advisor-trace.sh"

# Named profiles (advisor-profile.sh) map a name to a Chrome profile dir and
# CDP port. --profile is parsed below; PORT/ENDPOINT are only set after that.
PROFILE=""

if [ "$#" -lt 2 ]; then
 echo "usage: $0 <site> \"<prompt>\" [--profile <name>] [opencli ask flags...]" >&2
 exit 2
fi

# Arguments are parsed in any order: the site, the prompt, and the wrapper's
# own flags can appear in any sequence, and anything left over goes to
# opencli. The prompt is the first argument that is not the site and not a
# wrapper flag.
SITE=""
PROMPT=""
MODE=""
CONTRACT=""
REST=()
_seen_site=0
while [ "$#" -gt 0 ]; do
 case "$1" in
        --mode)
 MODE="${2:-background}"
 shift 2
            ;;
        --mode=*)
 MODE="${1#--mode=}"
 shift
            ;;
        --contract)
 CONTRACT=1
 shift
            ;;
        --contract=*)
 CONTRACT="${1#--contract=}"
 shift
            ;;
        --profile)
 PROFILE="${2:-}"
 shift 2
            ;;
        --profile=*)
 PROFILE="${1#--profile=}"
 shift
            ;;
        -*)
        # An unknown dash flag belongs to opencli, not to the wrapper.
        REST+=("$1")
 shift
            ;;
        *)
 if [ "$_seen_site" -eq 0 ]; then
 SITE="$1"; _seen_site=1
 elif [ -z "$PROMPT" ]; then
 PROMPT="$1"
 else
 REST+=("$1")
 fi
 shift
            ;;
 esac
done

if [ -z "$SITE" ] || [ -z "$PROMPT" ]; then
 echo "usage: $0 <site> \"<prompt>\" [--profile <name>] [opencli ask flags...]" >&2
 exit 2
fi
[ -z "$MODE" ] && MODE="background"
[ -z "$CONTRACT" ] && CONTRACT=0

# Resolve which advisor browser this ask drives; advisor-profile.sh owns the
# order (explicit --profile, then env vars, then the registry default).
. "$PROFILE_SH" || {
 echo "ERROR: cannot load $PROFILE_SH" >&2
 exit 2
}
advisor_profile_resolve "$PROFILE" || {
 echo "ERROR: unknown advisor profile '$PROFILE' (see: advisor-profile.sh list)" >&2
 exit 2
}

PORT="${OPENCLI_CDP_PORT:-9333}"
ENDPOINT="http://127.0.0.1:$PORT"
export OPENCLI_CDP_PORT="$PORT"

# One advisor site, one ask at a time. The CDP bridge bypasses OpenCLI's
# session lease (it talks straight to the page WebSocket), and `pick` closes
# duplicate tabs for a host, so two concurrent asks for the SAME site attach
# to the same page and type into the same composer: both report the first
# prompt's answer. Different sites are independent (own tab, own host match)
# and run in parallel safely - measured 30s wall for claude+chatgpt vs ~54s
# sequential.
#
# The lock is per site, held for the whole run including retries, and lives
# next to the browser profile so it is shared by every pi session on this
# machine. flock releases it if the process dies, so a crashed run never
# wedges the site.
PROFILE_DIR="${OPENCLI_CDP_PROFILE:-$HOME/.opencli/cdp-profile}"
LOCK_DIR="$PROFILE_DIR/.advisor-locks"
mkdir -p "$LOCK_DIR" 2>/dev/null || true
LOCK_FILE="$LOCK_DIR/$SITE.lock"
LOCK_TIMEOUT="${ADVISOR_ASK_LOCK_TIMEOUT:-900}"
if command -v flock >/dev/null 2>&1 && [ -d "$LOCK_DIR" ]; then
 exec {ADVISOR_LOCK_FD}>"$LOCK_FILE"
 LOCK_T0=$(date +%s%3N 2>/dev/null || echo 0)
 if ! flock -w "$LOCK_TIMEOUT" "$ADVISOR_LOCK_FD"; then
 echo "ERROR: another advisor-ask for '$SITE' is still running after ${LOCK_TIMEOUT}s; try a different site or retry later" >&2
 trace "lock" "timeout after ${LOCK_TIMEOUT}s"
 exit 1
 fi
 trace "lock" "waited $(( $(date +%s%3N 2>/dev/null || echo 0) - LOCK_T0 ))ms"
 log "acquired $SITE lock"
fi

# Emit the final result on stdout.
#
# With --contract, the advisor's text is parsed into fields and added under
# "contract". The adapter's own payload is left exactly as it was: the
# response text is still there, so a caller that ignores the contract still
# works, and the parsed fields are an addition, not a replacement.
emit_result() { # emit_result <adapter json>
 local out="$1"
 if [ "$CONTRACT" != "1" ]; then
 printf '%s\n' "$out"
 return 0
 fi
 python3 - "$CONTRACT_SH" "$out" <<'PYEOF'
import json, subprocess, sys
helper, raw = sys.argv[1], sys.argv[2]
try:
 doc = json.loads(raw)
except Exception:
 print(raw)
 sys.exit(0)
text = ""
data = doc.get("data")
if isinstance(data, list) and data:
 text = data[0].get("response", "") if isinstance(data[0], dict) else ""
elif isinstance(data, dict):
 text = data.get("answer_markdown", "")
try:
 out = subprocess.run([sys.executable, helper, "parse", text],
                      capture_output=True, text=True, timeout=20)
 parsed = json.loads(out.stdout) if out.stdout.strip() else {}
except Exception:
 parsed = {}
if parsed:
 doc["contract"] = {
   "ok": parsed.get("ok", False),
   "fields": parsed.get("fields", {}),
   "missing": parsed.get("missing", []),
 }
print(json.dumps(doc, ensure_ascii=False))
PYEOF
}

# --contract wraps the prompt in the structured answer template and parses
# the reply back into fields. It is opt-in: a plain ask still returns prose,
# which is what an ad-hoc question wants.
set -- "${REST[@]+"${REST[@]}"}"

CONTRACT_SH="$HERE/advisor-contract.py"
if [ "$CONTRACT" = "1" ]; then
 if [ ! -f "$CONTRACT_SH" ]; then
 echo "ERROR: contract helper not found at $CONTRACT_SH" >&2
 exit 1
 fi
 BUILT="$(python3 "$CONTRACT_SH" build "$PROMPT" 2>/dev/null || true)"
 if [ -n "$BUILT" ]; then
 PROMPT="$BUILT"
 trace "contract" "prompt wrapped"
 else
 echo "ERROR: could not build the contract prompt" >&2
 exit 1
 fi
fi

# Perplexity needs one CDP-specific default. The adapter's incognito toggle
# dispatches Ctrl+;, which is a native keypress and needs real visibility, so it
# can never succeed under CDP - the ask fails outright without this.
#
# --new is deliberately NOT injected: it navigates to "?new=1", which sometimes
# renders the composer before its submit button exists, and the adapter then
# fails with "Could not submit prompt (last: no-button)". The retry below
# recovers from that by navigating to a clean landing URL.
if [ "$SITE" = "perplexity" ]; then
 HAS_INCOGNITO=0
 for a in "$@"; do
 case "$a" in
            --incognito|--incognito=*|--no-incognito) HAS_INCOGNITO=1 ;;
 esac
 done
 [ "$HAS_INCOGNITO" -eq 0 ] && set -- "$@" --incognito=false
fi

case "$MODE" in
 background|visible|auto) ;;
    *)
 echo "unknown mode: $MODE (expected background, visible or auto)" >&2
 exit 2
        ;;
esac

# site -> (host used to find the CDP target, substring OpenCLI matches on,
# URL opened when no target exists yet)
case "$SITE" in
 claude) HOST="claude.ai"; TARGET_SUB="claude.ai"; TARGET_URL="https://claude.ai/new"; NEWCHAT="--new"; NEED_FRONT=1 ;;
 gemini) HOST="gemini.google.com"; TARGET_SUB="gemini.google.com"; TARGET_URL="https://gemini.google.com/app"; NEWCHAT="--new" ;;
 chatgpt) HOST="chatgpt.com"; TARGET_SUB="chatgpt.com"; TARGET_URL="https://chatgpt.com/"; NEWCHAT="--new" ;;
    # perplexity has no --new flag; it starts a new thread per search already.
 perplexity) HOST="perplexity.ai"; TARGET_SUB="perplexity.ai"; TARGET_URL="https://www.perplexity.ai/"; NEWCHAT="" ;;
    *)
 echo "unknown advisor site: $SITE" >&2
 echo "supported: claude gemini chatgpt perplexity" >&2
 exit 2
        ;;
esac

# A site whose quota is exhausted is skipped, not attempted. Perplexity's
# free tier blocks for hours at a time, and each blocked attempt costs two
# full timeouts.
if quota_cooling_down "$SITE"; then
 echo "ERROR: $SITE is in a quota cooldown (free search limit reached); skip it until the cooldown expires" >&2
 trace "quota-skip" "$SITE"
 exit 3
fi

# 1. Make sure the browser is up. The visible instance owns the profile
# exclusively, so switching to it stops the invisible one.
case "$MODE" in
 background)
 if ! "$BROWSER_SH" ensure; then
 echo "ERROR: could not start the invisible advisor browser; see ~/.opencli/cdp-profile/chrome.log" >&2
 exit 1
 fi
 trace "browser" "background ready"
        ;;
 visible)
 if ! "$BROWSER_SH" ensure-visible; then
 echo "ERROR: could not start the visible advisor browser" >&2
 exit 1
 fi
 trace "browser" "visible ready"
        ;;
 auto)
        # Prefer the invisible instance; only switch if the user has already
        # opened the site themselves in their own browser (nothing we can see).
 if ! "$BROWSER_SH" ensure; then
            "$BROWSER_SH" ensure-visible || {
 echo "ERROR: could not start any advisor browser" >&2
 exit 1
            }
 trace "browser" "auto ready"
 else
 trace "browser" "auto ready"
 fi
        ;;
esac

# The CDP endpoint must be exported BEFORE any cdp-target call. The target
# helper reads OPENCLI_CDP_ENDPOINT to decide which browser to talk to, and
# a stale default would pick a target belonging to a different browser
# instance - which then vanishes mid-ask and is reported as target-lost.
export OPENCLI_CDP_ENDPOINT="$ENDPOINT"

# 2. Exactly one page target per advisor site.
# An aged target is a liability: Perplexity's page accumulates old answers in
# the reused thread and its submit button stops responding, and the other
# sites sometimes sit in a half-settled state. A fresh target costs nothing,
# so the retry path replaces it wholesale.
TARGET_ID="$(node "$TARGET_SH" pick "$HOST" 2>/dev/null || true)"
if [ -z "$TARGET_ID" ]; then
 TARGET_ID="$(curl -sf --max-time 5 -X PUT "$ENDPOINT/json/new?$(python3 -c 'import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1], safe=""))' "$TARGET_URL")" \
        | python3 -c 'import json,sys
try:
 print(json.load(sys.stdin).get("id",""))
except Exception:
 pass' 2>/dev/null || true)"
 if [ -z "$TARGET_ID" ]; then
 echo "ERROR: could not create a CDP target for $SITE ($TARGET_URL)" >&2
 trace "target" "failed to create"
 exit 1
 fi
fi
trace "target" "id=${TARGET_ID:0:8}"

# 3. Wait for the page to mount its composer. A still-loading page has no
# composer and the adapter reports that as "composer not visible".
#
# Note: the submit button is NOT a usable readiness signal. On claude the send
# button stays visibility:hidden until text is typed, so requiring it here
# would always time out. The composer alone is the signal.
for _ in $(seq 1 24); do
 READY="$(node "$TARGET_SH" ready "$TARGET_ID" 2>/dev/null || echo no)"
 [ "$READY" = "yes" ] && break
 sleep 0.5
done
trace "composer" "ready=$READY"

# 4. Route OpenCLI through CDP and run the adapter's own ask command.
export OPENCLI_CDP_ENDPOINT="$ENDPOINT"
export OPENCLI_CDP_TARGET="$TARGET_SUB"
# The CDP layer has no daemon and no window, so window mode is meaningless.
# Unset it so an inherited OPENCLI_WINDOW=foreground cannot leak through.
unset OPENCLI_WINDOW

# 5. Run, with a bounded retry. Two transient failures show up in practice and
# both clear on a second attempt:
#      - "ask returned no data": the page was still settling when the adapter
# looked for the composer or the reply node.
#      - "requires a logged-in <site> session": the adapter's auth probe raced
# the page's own session restore, even though the page IS logged in.
# A genuine auth failure (the login really expired) also fails the retry,
# so this costs one extra run and no false positives.
ATTEMPTS="${ADVISOR_ASK_RETRIES:-2}"
LAST_OUT=""
LAST_RC=0
for attempt in $(seq 1 "$ATTEMPTS"); do
 if [ "$attempt" -gt 1 ]; then
 log "retrying ($attempt/$ATTEMPTS) after a transient failure"
 trace "retry" "attempt=$attempt"
        # Re-prime the page.
        #
        # A full RELOAD, not a navigation. Claude's SPA can wedge: the tab
        # keeps a live composer and a working send button, the turn title
        # updates, the status announcer says "Claude finished the response",
        # and yet the turn never renders into the DOM. The adapter then
        # times out with EMPTY_RESULT. Page.navigate to /new does NOT clear
        # that state (a retry with it failed on the same tab); Page.reload
        # does, because it re-runs the document and the app re-fetches the
        # thread. Verified on claude.ai: reload on the same target turned a
        # 5-minute EMPTY_RESULT into a correct answer immediately.
        #
        # Navigating the EXISTING target in place also avoids a race that
        # opening a new tab has: the tab can still be mid-navigation when the
        # adapter attaches, and then it reads chrome-error://chromewebdata/
        # and reports AUTH_REQUIRED for a site that is logged in fine.
        if [ -n "$TARGET_ID" ] && node "$TARGET_SH" reload "$TARGET_ID" >/dev/null 2>&1; then
 log "reloaded $SITE target to a fresh page"
        # The reload returns when the document is committed, but the app
        # paints the thread over the next seconds. Attaching before that
        # reads a nearly empty page and reports "no visible composer" for a
        # site that is logged in fine, so wait for the page to stop changing.
 node "$TARGET_SH" settle "$TARGET_ID" 20000 >/dev/null 2>&1 || true
 else
        # The target was lost or unusable. Open a replacement tab.
 node "$TARGET_SH" close "$TARGET_ID" >/dev/null 2>&1 || true
 TARGET_ID="$(curl -sf --max-time 8 -X PUT "$ENDPOINT/json/new?$(python3 -c 'import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1], safe=""))' "$TARGET_URL")" \
            | python3 -c 'import json,sys
try:
 print(json.load(sys.stdin).get("id",""))
except Exception:
 pass' 2>/dev/null || true)"
 if [ -z "$TARGET_ID" ]; then
 log "could not open a fresh tab; retrying on the same one"
 else
            # Prune any sibling tab for this host. OPENCLI_CDP_TARGET matches by
            # SUBSTRING, so two live tabs make the adapter's target selection
            # ambiguous and it can attach to the wrong (or a half-loaded) page.
 node "$TARGET_SH" pick "$HOST" "$TARGET_ID" >/dev/null 2>&1 || true
 fi
 fi
 for _ in $(seq 1 40); do
 [ -n "$TARGET_ID" ] && [ "$(node "$TARGET_SH" ready "$TARGET_ID" 2>/dev/null || echo no)" = "yes" ] && break
 sleep 0.5
 done
 fi
 LAST_ERR=""
 trace "ask-start" "attempt=$attempt"
 # Each ask gets its own conversation. Reusing the current one made a long
 # advisor thread fill up ("Context window full" on chatgpt, which then
 # refuses to send at all) and left stale composer text behind, so the
 # next ask failed for a reason that had nothing to do with the question.
 # A caller that passes its own --new is left alone.
 if [ -n "$NEWCHAT" ] && ! printf '%s\n' "$@" | grep -qx -- "--new"; then
 set -- "$@" "$NEWCHAT"
 fi
 # Claude only paints a streaming reply when its tab is the front tab of the
 # automation browser. In a background tab the server completes the turn and
 # the status announcer even says "Claude finished the response", but the
 # assistant message is never rendered, so the ask times out with an empty
 # result. Raising the tab costs nothing and turns a 2m16s timeout into ~10s.
 if [ "${NEED_FRONT:-0}" = "1" ] && [ -n "$TARGET_ID" ]; then
 node "$TARGET_SH" front "$TARGET_ID" >/dev/null 2>&1 || true
 fi
 LAST_OUT="$(opencli "$SITE" ask "$PROMPT" "$@" 2>/tmp/.advisor-ask-err.$$)"
 LAST_RC=$?
 trace "ask-done" "attempt=$attempt rc=$LAST_RC"
 LAST_ERR="$(cat /tmp/.advisor-ask-err.$$ 2>/dev/null || true)"
 rm -f /tmp/.advisor-ask-err.$$
 if [ "$LAST_RC" -eq 0 ] && printf '%s' "$LAST_OUT" | grep -q '"ok":true'; then
 trace "ok" "attempt=$attempt"
 emit_result "$LAST_OUT"
 exit 0
 fi
 # Say WHY before retrying. The retry used to be silent, so a 6-minute run
 # left no trace of whether attempt 1 timed out, lost its composer, or hit an
 # auth probe - and the answer was unguessable after the fact.
 classify_failure "$TARGET_ID" "$LAST_OUT $LAST_ERR"
 # A quota block is not transient. Retrying into it just burns another 10
 # minutes, so record a cooldown and stop.
 if printf '%s' "$QUOTA_REASON" | grep -q "quota-exhausted"; then
 mark_quota_cooldown "$SITE"
 exit 1
 fi
 if [ "$attempt" -lt "$ATTEMPTS" ]; then
 REASON="$(printf '%s %s' "$LAST_OUT" "$LAST_ERR" | tr '\n' ' ' | head -c 300)"
 log "attempt $attempt failed (rc=$LAST_RC): ${REASON:-<no output>}"
 fi
done

# stdout only. Adapters write diagnostics to stderr, and merging the two
# (the old 2>&1) put a "[perplexity] closeTab..." line in front of the JSON,
# which breaks any caller that parses the output as JSON.
emit_result "$LAST_OUT"
[ -n "$LAST_ERR" ] && printf '%s\n' "$LAST_ERR" >&2
exit "$LAST_RC"
