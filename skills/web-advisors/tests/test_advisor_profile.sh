#!/usr/bin/env bash
# Tests for advisor-profile.sh resolution. No browser is started: these only
# exercise name -> (dir, port) mapping and the precedence order.
#
# Run: bash tests/test_advisor_profile.sh
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL="$(cd "$HERE/.." && pwd)"
PASS=0
FAIL=0

ok()   { PASS=$((PASS+1)); printf 'ok   %s\n' "$1"; }
bad()  { FAIL=$((FAIL+1)); printf 'FAIL %s\n' "$1"; }
check(){ # <desc> <expected> <actual>
 if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 (want [$2] got [$3])"; fi
}

# Isolated registry so the test never touches the real one.
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export ADVISOR_PROFILE_REGISTRY="$TMP/cdp-profiles.json"
export HOME="$TMP/home"
mkdir -p "$HOME"

. "$SKILL/scripts/advisor-profile.sh"

# --- seed two profiles, primary as default -------------------------------
advisor_profile_env >/dev/null 2>&1 || true   # no-op; keeps set -u honest
_profile_mut() { :; }

# Build the registry through the script's own CLI so the format stays honest.
bash "$SKILL/scripts/advisor-profile.sh" add primary --port 9336 --dir /tmp/p-dir >/dev/null
bash "$SKILL/scripts/advisor-profile.sh" add work     --port 9337 >/dev/null
bash "$SKILL/scripts/advisor-profile.sh" use primary >/dev/null

# 1. explicit name resolves to its own dir+port
advisor_profile_resolve work
check "explicit name sets port"        "9337" "$OPENCLI_CDP_PORT"
check "explicit name sets dir"         "$HOME/.opencli/cdp-profile-work" "$OPENCLI_CDP_PROFILE"

# 2. unknown explicit name fails (caller turns this into an error)
if advisor_profile_resolve nosuch >/dev/null 2>&1; then
 bad "unknown name should fail"
else
 ok "unknown name fails"
fi

# 3. registry default applies when nothing is set
unset OPENCLI_CDP_PORT OPENCLI_CDP_PROFILE
advisor_profile_resolve
check "registry default port"          "9336" "$OPENCLI_CDP_PORT"
check "registry default dir"           "/tmp/p-dir" "$OPENCLI_CDP_PROFILE"

# 4. already-exported env vars win over the registry default
OPENCLI_CDP_PORT=9999 OPENCLI_CDP_PROFILE=/tmp/explicit
advisor_profile_resolve
check "env port beats registry"        "9999" "$OPENCLI_CDP_PORT"
check "env dir beats registry"         "/tmp/explicit" "$OPENCLI_CDP_PROFILE"
unset OPENCLI_CDP_PORT OPENCLI_CDP_PROFILE

# 5. no registry at all -> resolve is a no-op, built-in defaults apply
mv "$ADVISOR_PROFILE_REGISTRY" "$TMP/gone.json"
advisor_profile_resolve
check "missing registry leaves port unset" "" "${OPENCLI_CDP_PORT:-}"
mv "$TMP/gone.json" "$ADVISOR_PROFILE_REGISTRY"

# 6. duplicate port is refused
if bash "$SKILL/scripts/advisor-profile.sh" add clash --port 9336 >/dev/null 2>&1; then
 bad "duplicate port should be refused"
else
 ok "duplicate port refused"
fi

# 7. removing the default is refused
if bash "$SKILL/scripts/advisor-profile.sh" remove primary >/dev/null 2>&1; then
 bad "removing the default should be refused"
else
 ok "removing default refused"
fi

echo
if [ "$FAIL" -eq 0 ]; then
 echo "PASS: $PASS checks"
 exit 0
fi
echo "FAIL: $FAIL of $((PASS+FAIL)) checks failed"
exit 1
