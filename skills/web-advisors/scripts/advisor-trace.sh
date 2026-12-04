#!/usr/bin/env bash
# Lifecycle trace, quota cooldown, and failure classification for advisor asks.
#
# Sourced by advisor-ask.sh; not meant to be run on its own.
#
# The trace exists because a failed ask used to cost up to 600s and leave no
# evidence of where the time went, so the cause could not be told apart from
# the adapter's error string alone. One line per stage carries a millisecond
# stamp, and on failure a one-shot page snapshot records what the page
# actually looked like.
#
# The trace goes to stderr and to $ADVISOR_ASK_TRACE (default: none). It never
# touches stdout, which stays the adapter's pure JSON.

TRACE_FILE="${ADVISOR_ASK_TRACE:-}"
TRACE_T0="${TRACE_T0:-$(date +%s%3N 2>/dev/null || echo 0)}"

trace() { # trace <stage> <detail...>
 local stage="$1"; shift
 local now elapsed
 now=$(date +%s%3N 2>/dev/null || echo 0)
 elapsed=$(( now - TRACE_T0 ))
 [ -n "$TRACE_FILE" ] && printf '%s %s %s\n' "$now" "$stage" "$*" >> "$TRACE_FILE"
 log "trace ${stage} ${elapsed}ms $*"
}

# Perplexity's free tier has a hard search quota. When it runs out, a modal
# covers the composer and every ask fails with COMPOSE_FAILED - which looks
# exactly like a broken adapter. The quota block is detected here and turned
# into a cooldown, so a blocked site is skipped instead of retried into.
QUOTA_DIR="${QUOTA_DIR:-}"
QUOTA_REASON="${QUOTA_REASON:-}"

quota_dir() {
 [ -n "$QUOTA_DIR" ] && { printf '%s' "$QUOTA_DIR"; return 0; }
 local d="${PROFILE_DIR:-$HOME/.opencli/cdp-profile}/.advisor-locks"
 mkdir -p "$d" 2>/dev/null || true
 QUOTA_DIR="$d"
 printf '%s' "$QUOTA_DIR"
}

mark_quota_cooldown() { # mark_quota_cooldown <site>
 local site="$1" until now dir
 dir="$(quota_dir)"
 now=$(date +%s 2>/dev/null || echo 0)
 until=$(( now + ${ADVISOR_QUOTA_COOLDOWN:-3600} ))
 printf '%s\n' "$until" > "$dir/$site.quota" 2>/dev/null || true
 log "quota exhausted for $site - skipping it for $(( until - now ))s"
}

quota_cooling_down() { # quota_cooling_down <site>
 local site="$1" dir until now
 dir="$(quota_dir)"
 [ -f "$dir/$site.quota" ] || return 1
 until="$(cat "$dir/$site.quota" 2>/dev/null || echo 0)"
 now=$(date +%s 2>/dev/null || echo 0)
 [ "$until" -gt "$now" ] || { rm -f "$dir/$site.quota" 2>/dev/null || true; return 1; }
 return 0
}

# Classify a failed attempt from the page's own state, not from the error
# string. Sets QUOTA_REASON and logs the label.
classify_failure() { # classify_failure <targetId> <output>
 local tid="$1" out="$2" diag reason
 diag="$(node "$TARGET_SH" diagnose "$tid" 2>/dev/null || echo '{}')"
 reason="$(printf '%s' "$out" | tr '\n' ' ' | head -c 200)"
 case "$diag" in
   *'"composer":false'*) reason="composer-missing | $reason" ;;
   *'"loginWall":[1-9]'*) reason="login-wall | $reason" ;;
 esac
 if printf '%s' "$diag" | grep -qi "free search limit\|search limit reached\|quota"; then
 reason="quota-exhausted | $reason"
 elif printf '%s' "$diag" | grep -q '"modal":[1-9]'; then
 reason="modal-blocking | $reason"
 elif printf '%s' "$diag" | grep -q '"submit":false'; then
 reason="submit-missing | $reason"
 elif printf '%s' "$diag" | grep -q '"error"'; then
 reason="target-lost | $reason"
 fi
 QUOTA_REASON="$reason"
 trace "failure-class" "$reason"
 [ -n "$TRACE_FILE" ] && printf '%s page %s\n' "$(date +%s%3N)" "$diag" >> "$TRACE_FILE"
}
