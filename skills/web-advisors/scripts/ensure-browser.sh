#!/usr/bin/env bash
# Ensure a Chromium browser with the OpenCLI extension is running and connected.
#
# OpenCLI auto-starts its *daemon* on the first browser command, but it does
# NOT launch Chrome itself - if no browser is running you get
# BROWSER_CONNECT / "extension not connected". This script closes that gap:
# it starts a browser when none is up, then waits for the extension to attach.
#
# Usage:
# ensure-browser.sh            # check, launch if needed, wait for extension
# ensure-browser.sh --check    # report only, never launch (exit 0 = ready)
# ensure-browser.sh --json     # emit the doctor payload as JSON
#
# Env:
# OPENCLI_BROWSER_BIN override the browser binary to launch
# (default: first of brave-browser, google-chrome,
# chromium, chromium-browser, microsoft-edge found on PATH)
set -euo pipefail

MODE="ensure"
JSON=0
for arg in "$@"; do
 case "$arg" in
    --check) MODE="check" ;;
    --json) JSON=1 ;;
    -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "unknown arg: $arg" >&2; exit 2 ;;
 esac
done

log() { [ "$JSON" = 1 ] || printf '%s\n' "$*" >&2; }

# --- 1. Is a Chromium browser already running? -------------------------------
browser_running() {
  # Match the browser main process, not renderers/GPU helpers.
 pgrep -f 'brave($| )|brave-browser|/chrome($| )|google-chrome|chromium($| )|chromium-browser|microsoft-edge' \
    >/dev/null 2>&1
}

pick_browser() {
 if [ -n "${OPENCLI_BROWSER_BIN:-}" ]; then printf '%s' "$OPENCLI_BROWSER_BIN"; return 0; fi
 for b in brave-browser google-chrome chromium chromium-browser microsoft-edge; do
 if command -v "$b" >/dev/null 2>&1; then printf '%s' "$b"; return 0; fi
 done
 return 1
}

# --- 2. Extension connected? -------------------------------------------------
extension_ready() {
  # `opencli doctor` reports daemonRunning + extensionConnected as booleans.
 opencli doctor 2>/dev/null | python3 -c '
import json,sys
try:
 d=json.load(sys.stdin)["data"]
except Exception:
 sys.exit(1)
sys.exit(0 if d.get("daemonRunning") and d.get("extensionConnected") else 1)
' 2>/dev/null
}

# --- 3. Act ------------------------------------------------------------------
if [ "$MODE" = "check" ]; then
 if extension_ready; then
 log "ready: daemon + extension connected"
 [ "$JSON" = 1 ] && opencli doctor 2>/dev/null
 exit 0
 fi
 log "not ready"
 [ "$JSON" = 1 ] && opencli doctor 2>/dev/null || true
 exit 1
fi

if ! browser_running; then
 BIN="$(pick_browser || true)"
 if [ -z "$BIN" ]; then
 echo "ensure-browser: no Chromium browser found on PATH." >&2
 echo " Install Chrome/Brave/Chromium, or set OPENCLI_BROWSER_BIN." >&2
 exit 3
 fi
 log "no browser running - launching $BIN"
  # Detach so the script (and the agent) does not block on the browser process.
 nohup "$BIN" >/dev/null 2>&1 &
 disown 2>/dev/null || true
fi

# The daemon auto-starts on the first browser command; the extension then needs
# a moment to reconnect (this is the same race that makes the first `ask` after
# `opencli daemon restart` return EMPTY_RESULT).
log "waiting for the OpenCLI extension to connect..."
for i in $(seq 1 60); do
 if extension_ready; then
 log "ready after ${i}s"
 [ "$JSON" = 1 ] && opencli doctor 2>/dev/null
 exit 0
 fi
 sleep 1
done

echo "ensure-browser: extension did not connect within 60s." >&2
echo " Check that the OpenCLI extension is installed and enabled in the browser." >&2
echo " Diagnostic: opencli doctor" >&2
exit 1
