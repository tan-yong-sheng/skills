#!/usr/bin/env bash
# Ask one web advisor (ChatGPT, Gemini, Claude, Perplexity) through the shared
# OpenCLI CDP transport. This is the web-advisors skill's entry point; it owns
# the site table and the answer contract, and delegates every browser,
# profile, lock and retry concern to the transport.
#
# Usage:
# advisor-ask.sh <site> "<prompt>" [--contract] [--profile <name>] [--mode M]
#                [opencli ask flags...]
#
#   --contract  wrap the prompt in the structured answer template and add a
#               "contract" object to the JSON on stdout (opt-in)
#   --profile   browser profile to use (default: primary)
#   --mode      background (default) | visible | auto
#
# Output: the adapter's JSON on stdout, plus "contract" when --contract was
# given. Exit code is the transport's.
#
# The transport lives outside this skill so other skills can reuse it:
#   ${ADVISOR_TRANSPORT_DIR:-$HOME/.opencli/scripts/advisor}/advisor-ask.sh
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
TRANSPORT="${ADVISOR_TRANSPORT_DIR:-$HOME/.opencli/scripts/advisor}/advisor-ask.sh"
CONTRACT_SH="$HERE/advisor-contract.py"

SITE=""; PROMPT=""; CONTRACT=0; MODE=""; PROFILE=""
REST=()
_seen=0
while [ "$#" -gt 0 ]; do
 case "$1" in
        --contract) CONTRACT=1; shift ;;
        --contract=*) CONTRACT="${1#--contract=}"; shift ;;
        --profile) PROFILE="$2"; shift 2 ;;
        --profile=*) PROFILE="${1#--profile=}"; shift ;;
        --mode) MODE="$2"; shift 2 ;;
        --mode=*) MODE="${1#--mode=}"; shift ;;
        -*) REST+=("$1"); shift ;;
        *)
 if [ "$_seen" -eq 0 ]; then SITE="$1"; _seen=1
 elif [ -z "$PROMPT" ]; then PROMPT="$1"
 else REST+=("$1"); fi
 shift
            ;;
 esac
done

if [ -z "$SITE" ] || [ -z "$PROMPT" ]; then
 echo "usage: $0 <site> \"<prompt>\" [--contract] [--profile <name>] [--mode M] [opencli ask flags...]" >&2
 exit 2
fi

# site -> (host, url opened on create, front tab needed, fresh-chat flag,
# adapter flags). This is the only site-specific knowledge in the skill.
case "$SITE" in
 claude)    HOST="claude.ai";         URL="https://claude.ai/new";            FRONT=1; NEWCHAT="--new"; EXTRA=() ;;
 gemini)    HOST="gemini.google.com"; URL="https://gemini.google.com/app";     FRONT=0; NEWCHAT="--new"; EXTRA=() ;;
 chatgpt)   HOST="chatgpt.com";       URL="https://chatgpt.com/";             FRONT=0; NEWCHAT="--new"; EXTRA=() ;;
 perplexity) HOST="perplexity.ai";    URL="https://www.perplexity.ai/";       FRONT=0; NEWCHAT="";      EXTRA=(--incognito=false) ;;
    *)
 echo "unknown advisor site: $SITE (supported: claude gemini chatgpt perplexity)" >&2
 exit 2
        ;;
esac

# --contract wraps the prompt in the structured answer template and parses the
# reply back into fields. It is opt-in: a plain ask still returns prose.
if [ "$CONTRACT" = "1" ]; then
 BUILT="$(python3 "$CONTRACT_SH" build "$PROMPT" 2>/dev/null || true)"
 if [ -z "$BUILT" ]; then
 echo "ERROR: could not build the contract prompt" >&2
 exit 1
 fi
 PROMPT="$BUILT"
fi

set -- "${REST[@]+"${REST[@]}"}"
ARGS=("$SITE" "$PROMPT" --host "$HOST" --url "$URL")
[ "$FRONT" = "1" ] && ARGS+=(--front)
[ -n "$NEWCHAT" ] && ARGS+=(--newchat "$NEWCHAT")
[ -n "$MODE" ] && ARGS+=(--mode "$MODE")
[ -n "$PROFILE" ] && ARGS+=(--profile "$PROFILE")
[ "${#EXTRA[@]}" -gt 0 ] && ARGS+=("${EXTRA[@]}")
ARGS+=("$@")

if [ ! -x "$TRANSPORT" ]; then
 echo "ERROR: the advisor transport is missing at $TRANSPORT" >&2
 echo "It lives in ~/.opencli/scripts/advisor/. Set ADVISOR_TRANSPORT_DIR if it is elsewhere." >&2
 exit 2
fi

if OUT="$("$TRANSPORT" "${ARGS[@]}")"; then RC=0; else RC=$?; fi

if [ "$CONTRACT" = "1" ] && [ $RC -eq 0 ]; then
 # The adapter JSON goes in on a file, not stdin: `python3 -` would read the
 # script itself from stdin and leave nothing for the payload.
 CONTRACT_TMP="$(mktemp -t advisor-contract-XXXXXX)"
 printf '%s' "$OUT" > "$CONTRACT_TMP"
 OUT="$(python3 - "$CONTRACT_SH" "$CONTRACT_TMP" <<'PYEOF'
import json, subprocess, sys
helper, path = sys.argv[1], sys.argv[2]
raw = open(path, encoding="utf-8", errors="replace").read()
try:
 doc = json.loads(raw)
except Exception:
 print(raw)
 sys.exit(0)
text = ""
data = doc.get("data")
if isinstance(data, list) and data and isinstance(data[0], dict):
 text = data[0].get("response") or ""
elif isinstance(data, dict):
 text = data.get("answer_markdown") or data.get("response") or ""
try:
 out = subprocess.run(["python3", helper, "parse", text],
                      capture_output=True, text=True, timeout=20)
 parsed = json.loads(out.stdout) if out.stdout.strip() else {}
except Exception:
 parsed = {}
if parsed:
 doc["contract"] = {"ok": parsed.get("ok", False),
                    "fields": parsed.get("fields", {}),
                    "missing": parsed.get("missing", [])}
print(json.dumps(doc, ensure_ascii=False))
PYEOF
)"
 rm -f "$CONTRACT_TMP"
fi

printf '%s\n' "$OUT"
exit $RC
