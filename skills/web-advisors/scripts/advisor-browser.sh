#!/usr/bin/env bash
# Manage the headless advisor browser that serves OpenCLI over CDP.
#
# OpenCLI has two browser layers:
#   - BrowserBridge (default): drives the OpenCLI Chrome extension, which
# creates a REAL window. Even with --window background the window manager
# stacks it on top and the extension creates its tab with active:true, so
# the run steals focus and covers the user's desktop.
#   - CDPBridge: talks Chrome DevTools Protocol straight to a page target.
# No extension, no daemon, no window.
#
# This script owns the CDPBridge side: one dedicated Chrome profile with its
# own login state, running on a virtual X display so it is invisible to the
# user's desktop.
#
# Why a virtual display and not --headless: Claude, Kimi, Gemini and ChatGPT
# all serve a Cloudflare interstitial ("Just a moment...") to headless Chrome,
# and the adapters cannot type into that page. A real Chrome on an Xvfb
# display is not headless, so the challenge is not served, and the display is
# invisible to the user's desktop.
#
# Usage:
# advisor-browser.sh start     # invisible instance (default)
# advisor-browser.sh login     # one-time visible window to log into the sites
# advisor-browser.sh stop
# advisor-browser.sh restart
# advisor-browser.sh status
# advisor-browser.sh ensure    # start only if not running (the ask path uses this)
# advisor-browser.sh ensure-visible   # start a HEADED instance on the user's display
#
# Two visibility modes, one profile:
# invisible (default) - Chrome on a virtual X display (Xvfb). The user sees
# nothing; this is what advisor runs use.
# visible             - Chrome on the user's real display, so the user can
# watch the advisor work and even type into the page themselves. Opt-in
# only: it takes over the screen.
# The two modes share one profile directory, so only one can run at a time;
# switching modes stops the other.
#
# Env:
# OPENCLI_CDP_PORT CDP port (default 9333)
# OPENCLI_CDP_PROFILE Chrome user-data-dir (default ~/.opencli/cdp-profile)
# OPENCLI_CDP_CHROME Chrome/Chromium binary
# OPENCLI_CDP_DISPLAY X display for the invisible browser (default :99)
# OPENCLI_CDP_MODE headless | xvfb (default xvfb) - the INVISIBLE mode's flavour
# ADVISOR_VISIBLE_DISPLAY X display for the visible browser (default: the inherited DISPLAY)

set -u

# Named profiles (see advisor-profile.sh) map a name to a Chrome profile dir
# and a CDP port. --profile is a wrapper-level flag, so pull it out of the
# argument list before the subcommand dispatch below, then resolve it BEFORE
# PORT/PROFILE_DIR are derived - every path and pid file hangs off those two.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROFILE_SH="$HERE/advisor-profile.sh"
PROFILE=""
_args=()
while [ "$#" -gt 0 ]; do
 case "$1" in
 --profile) PROFILE="${2:-}"; shift 2 ;;
 --profile=*) PROFILE="${1#--profile=}"; shift ;;
 *) _args+=("$1"); shift ;;
 esac
done
set -- ${_args[@]+"${_args[@]}"}
unset _args

. "$PROFILE_SH" || {
 echo "advisor-browser: cannot load $PROFILE_SH" >&2
 exit 2
}
advisor_profile_resolve "$PROFILE" || {
 echo "advisor-browser: unknown profile '$PROFILE' (see: advisor-profile.sh list)" >&2
 exit 2
}

PORT="${OPENCLI_CDP_PORT:-9333}"
PROFILE_DIR="${OPENCLI_CDP_PROFILE:-$HOME/.opencli/cdp-profile}"
CHROME="${OPENCLI_CDP_CHROME:-$(command -v google-chrome || command -v chromium || command -v chromium-browser || true)}"
DISPLAY_NUM="${OPENCLI_CDP_DISPLAY:-:99}"
MODE="${OPENCLI_CDP_MODE:-xvfb}"
PID_FILE="$PROFILE_DIR/.opencli-cdp.pid"
XVFB_PID_FILE="$PROFILE_DIR/.opencli-xvfb.pid"
# Marker present only while a USER-VISIBLE login window is open. The xvfb
# instance is invisible to the desktop, so it is safe to drive.
VISIBLE_MARKER="$PROFILE_DIR/.opencli-cdp-visible"
LOG_FILE="$PROFILE_DIR/chrome.log"
ENDPOINT="http://127.0.0.1:$PORT"

ADVISOR_URLS=(
    "https://claude.ai/new"
    "https://gemini.google.com/app"
    "https://chatgpt.com/"
    "https://www.perplexity.ai/"
)

# Chrome does NOT read http_proxy/https_proxy from the environment on
# Linux, and it does not use the GNOME proxy setting unless it is told to.
# So a browser launched without an explicit --proxy-server has no proxy at
# all. In an environment where the only egress is through a proxy, that
# browser shows "ERR_PROXY_CONNECTION_FAILED" on every page - which reads
# as a broken site rather than a missing proxy, and it also makes a
# Cloudflare challenge page impossible to pass.
#
# The proxy is therefore passed explicitly. An explicit empty
# --proxy-server="direct://" is used when the environment asks for no
# proxy, so the browser never silently picks up a stale one.
proxy_server() {
    # Prefer an explicit override, then the standard env vars.
    if [ -n "${OPENCLI_CDP_PROXY:-}" ]; then
        printf '%s' "$OPENCLI_CDP_PROXY"
        return 0
    fi
    local p="${HTTPS_PROXY:-${https_proxy:-}}"
    [ -z "$p" ] && p="${HTTP_PROXY:-${http_proxy:-}}"
    if [ -n "$p" ]; then
        # A proxy URL may carry credentials as userinfo, but Chrome's
        # --proxy-server flag does not accept them. The userinfo is split
        # off here and handed to Chrome separately (see proxy_credentials).
        printf '%s' "$p" | sed -E 's#^([a-z]+://)[^/@]+@#\1#'
        return 0
    fi
    # No proxy in the environment: say so explicitly rather than leaving
    # Chrome to its own defaults.
    printf 'direct://'
}

# Chrome cannot take proxy credentials from a URL, so they are passed as
# the separate --proxy-server flag pair Chrome does understand is not
# available either; the practical route is to keep the credentialed proxy
# in the environment and let Chrome authenticate through it. When the
# environment proxy carries userinfo, the credentials are surfaced here so
# the caller can decide (they are never written to disk or to a log).
proxy_credentials() {
    local p="${HTTPS_PROXY:-${https_proxy:-}}"
    [ -z "$p" ] && p="${HTTP_PROXY:-${http_proxy:-}}"
    printf '%s' "$p" | sed -nE 's#^[a-z]+://([^/@]+)@.*#\1#p'
}

log() { printf '[advisor-browser] %s\n' "$*" >&2; }

is_running() {
 curl -sf --max-time 2 "$ENDPOINT/json/version" >/dev/null 2>&1
}

is_headless() {
 curl -sf --max-time 2 "$ENDPOINT/json/version" | grep -qi 'HeadlessChrome'
}

# True when a user-visible login window is open (must never be driven).
is_user_visible() {
 [ -f "$VISIBLE_MARKER" ]
}

# Which display the visible browser should use.
visible_display() {
 printf '%s' "${ADVISOR_VISIBLE_DISPLAY:-${DISPLAY:-}}"
}

chrome_pid() {
 if [ -f "$PID_FILE" ]; then
 local pid
 pid="$(cat "$PID_FILE" 2>/dev/null || true)"
 if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
 printf '%s' "$pid"
 return 0
 fi
 fi
 pgrep -f "user-data-dir=$PROFILE_DIR" 2>/dev/null | head -1
}

# Start the virtual X display if it is not already up.
ensure_xvfb() {
 if [ -e "/tmp/.X11-unix/X${DISPLAY_NUM#:}" ]; then
 return 0
 fi
 command -v Xvfb >/dev/null 2>&1 || {
 log "ERROR: Xvfb not found (install xvfb) or set OPENCLI_CDP_MODE=headless"
 return 1
    }
 log "starting Xvfb on $DISPLAY_NUM"
 nohup Xvfb "$DISPLAY_NUM" -screen 0 1920x1080x24 -nolisten tcp >"$PROFILE_DIR/xvfb.log" 2>&1 &
 echo $! >"$XVFB_PID_FILE"
 disown $! 2>/dev/null || true
 local i
 for i in $(seq 1 20); do
 [ -e "/tmp/.X11-unix/X${DISPLAY_NUM#:}" ] && return 0
 sleep 0.2
 done
 log "ERROR: Xvfb did not come up"
 return 1
}

stop() {
 local pid
 pid="$(chrome_pid || true)"
 if [ -n "$pid" ]; then
 log "stopping chrome pid $pid"
 kill "$pid" 2>/dev/null || true
 for _ in 1 2 3 4 5 6 7 8 9 10; do
 kill -0 "$pid" 2>/dev/null || break
 sleep 0.3
 done
 kill -9 "$pid" 2>/dev/null || true
 fi
 rm -f "$PID_FILE" "$VISIBLE_MARKER"
 for _ in 1 2 3 4 5 6 7 8 9 10; do
 is_running || break
 sleep 0.3
 done
}

launch() {
 local mode="$1"   # headless | xvfb | headed
 if [ -z "$CHROME" ] || [ ! -x "$CHROME" ]; then
 log "ERROR: no Chrome/Chromium binary found (set OPENCLI_CDP_CHROME)"
 return 1
 fi
 mkdir -p "$PROFILE_DIR"
    # --password-store=basic keeps cookie encryption self-contained (no
    # keyring prompt) so the visible login and later invisible runs agree.
 local flags=(
        --no-first-run
        --no-default-browser-check
        --disable-session-crashed-bubble
        --hide-crash-restore-bubble
        --password-store=basic
        --remote-debugging-port="$PORT"
        --remote-debugging-address=127.0.0.1
        --user-data-dir="$PROFILE_DIR"
        --no-sandbox
    )
    # The proxy flag is explicit in both directions, so the browser's
    # network path matches this shell's network path.
    flags+=(--proxy-server="$(proxy_server)")
 local env_display=""
 case "$mode" in
 headless)
 flags+=(--headless=new --disable-gpu)
            ;;
 xvfb)
 ensure_xvfb || return 1
 env_display="$DISPLAY_NUM"
            ;;
 headed)
 env_display="$(visible_display)"
 if [ -z "$env_display" ]; then
 log "ERROR: no display for the visible browser (set ADVISOR_VISIBLE_DISPLAY or DISPLAY)"
 return 1
 fi
            ;;
 esac
 [ "$mode" = headed ] && : >"$VISIBLE_MARKER"

 log "launching chrome ($mode) on port $PORT, profile $PROFILE_DIR${env_display:+ display $env_display}"
 if [ -n "$env_display" ]; then
 DISPLAY="$env_display" nohup "$CHROME" "${flags[@]}" about:blank >"$LOG_FILE" 2>&1 &
 else
 nohup "$CHROME" "${flags[@]}" about:blank >"$LOG_FILE" 2>&1 &
 fi
 local pid=$!
 echo "$pid" >"$PID_FILE"
 disown "$pid" 2>/dev/null || true

 local i
 for i in $(seq 1 40); do
 if is_running; then
 log "ready: $ENDPOINT"
 return 0
 fi
 if ! kill -0 "$pid" 2>/dev/null; then
 log "ERROR: chrome exited early; see $LOG_FILE"
 tail -5 "$LOG_FILE" >&2 || true
 return 1
 fi
 sleep 0.25
 done
 log "ERROR: timed out waiting for $ENDPOINT; see $LOG_FILE"
 return 1
}

status() {
 if is_running; then
 local pid mode
 pid="$(chrome_pid || true)"
 if is_headless; then mode=headless; else mode=virt; fi
 if is_user_visible; then mode="HEADED-VISIBLE"; fi
 log "running ($mode, pid ${pid:-unknown}) on $ENDPOINT"
 curl -sf --max-time 2 "$ENDPOINT/json/version" \
            | python3 -c 'import json,sys; d=json.load(sys.stdin); print(" browser:", d.get("Browser"))' 2>/dev/null || true
 return 0
 fi
 log "not running"
 return 1
}

case "${1:-status}" in
 start)
 if is_running; then
 if is_user_visible; then
 log "a headed login window is running; run '$0 login' to use it or '$0 restart' to replace it"
 exit 1
 fi
 log "already running"
 exit 0
 fi
 launch "$MODE"
        ;;
 login)
        # The visible login window must own the profile exclusively: stop any
        # running instance first, then open the advisor sites for the user.
 stop
 launch headed
 cat <<EOF

Log in to each advisor site in the window that just opened:
$(printf '  - %s\n' "${ADVISOR_URLS[@]}")

When you are done, close the window (or run: $0 stop). The next advisor
command relaunches the invisible instance with the same profile.
EOF
        ;;
 stop)
 stop
 log "stopped"
        ;;
 restart)
 stop
 launch "$MODE"
        ;;
 status)
 status
        ;;
 ensure)
 if is_running; then
 if is_user_visible; then
 log "ERROR: a user-visible advisor window is already running on port $PORT."
 log "Advisor runs need the invisible instance. Use '$0 ensure-visible' to"
 log "drive the visible one on purpose, or '$0 stop' to go back to invisible."
 exit 1
 fi
 exit 0
 fi
 launch "$MODE"
        ;;
 ensure-visible)
        # Opt-in foreground mode: the user watches the advisor work. The visible
        # instance owns the profile exclusively, so the invisible one must go.
 if is_running && ! is_user_visible; then
 log "stopping the invisible instance to switch to the visible one"
 stop
 fi
 if is_running; then
 exit 0
 fi
 launch headed
        ;;
    *)
 echo "usage: $0 [--profile <name>] {start|login|stop|restart|status|ensure|ensure-visible}" >&2
 exit 2
        ;;
esac
