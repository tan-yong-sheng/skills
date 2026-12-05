#!/usr/bin/env bash
# Named advisor browser profiles: one Chrome user-data-dir plus one CDP port.
#
# Why this exists: advisor-ask.sh and advisor-browser.sh already honour
# OPENCLI_CDP_PROFILE and OPENCLI_CDP_PORT, but setting two environment
# variables by hand for every call is not a usable way to switch accounts.
# This script is the single place that maps a NAME to that pair, so the same
# name means the same browser everywhere.
#
# The registry is machine state, not skill code: it lives at
# ~/.opencli/cdp-profiles.json (gitignored) because it holds absolute paths
# and ports that differ per machine. Every pi session on this machine reads
# the same file.
#
# Usage:
#   advisor-profile.sh list
#   advisor-profile.sh add <name> --port <n> [--dir <path>]
#   advisor-profile.sh remove <name>
#   advisor-profile.sh use <name>        # make it the default profile
#   advisor-profile.sh env <name>        # print export lines, for `eval`
#
# advisor-ask.sh and advisor-browser.sh accept `--profile <name>` and read
# this same registry. Resolution order in those scripts:
#   1. --profile <name> / OPENCLI_CDP_PROFILE_NAME   (explicit, must exist)
#   2. OPENCLI_CDP_PORT / OPENCLI_CDP_PROFILE already set (current behaviour)
#   3. the registry's "default" entry
#   4. built-in defaults (port 9333, ~/.opencli/cdp-profile)
#
# Sourced by the other scripts for advisor_profile_env; safe to run directly.

set -u

REGISTRY="${ADVISOR_PROFILE_REGISTRY:-$HOME/.opencli/cdp-profiles.json}"

_die() { echo "advisor-profile: $*" >&2; exit 1; }

_have_python3() { command -v python3 >/dev/null 2>&1; }

# --- registry primitives -------------------------------------------------

_registry_read() { # -> JSON on stdout, empty when absent/unreadable
 [ -f "$REGISTRY" ] || return 0
 python3 - "$REGISTRY" <<'PY'
import json, sys
try:
    with open(sys.argv[1]) as fh:
        json.load(fh)
except Exception:
    sys.exit(0)
sys.stdout.write(open(sys.argv[1]).read())
PY
}

_profile_field() { # <name> <field> -> value on stdout; rc 1 when absent
 _have_python3 || return 1
 [ -f "$REGISTRY" ] || return 1
 python3 - "$REGISTRY" "$1" "$2" <<'PY'
import json, sys
try:
    with open(sys.argv[1]) as fh:
        data = json.load(fh)
except Exception:
    sys.exit(1)
profiles = data.get("profiles") or {}
entry = profiles.get(sys.argv[2])
if not isinstance(entry, dict):
    sys.exit(1)
value = entry.get(sys.argv[3])
if value is None:
    sys.exit(1)
print(value)
PY
}

_profile_names() { # -> one name per line
 _have_python3 || return 0
 [ -f "$REGISTRY" ] || return 0
 python3 - "$REGISTRY" <<'PY'
import json, sys
try:
    with open(sys.argv[1]) as fh:
        data = json.load(fh)
except Exception:
    sys.exit(0)
for name in (data.get("profiles") or {}):
    print(name)
PY
}

_default_name() {
 _have_python3 || return 0
 [ -f "$REGISTRY" ] || return 0
 python3 - "$REGISTRY" <<'PY'
import json, sys
try:
    with open(sys.argv[1]) as fh:
        data = json.load(fh)
except Exception:
    sys.exit(0)
print(data.get("default") or "")
PY
}

# The registry's default profile name, or empty.
advisor_profile_default_name() { _default_name; }

# Resolve which advisor browser this invocation drives and export
# OPENCLI_CDP_PROFILE / OPENCLI_CDP_PORT. Order: an explicit name (must exist,
# else rc 1), then env vars already set (left alone), then the registry
# default, then nothing (the caller's built-in defaults apply).
advisor_profile_resolve() { # [name]
 local name="${1:-}"
 if [ -n "$name" ]; then
 advisor_profile_env "$name"
 return $?
 fi
 if [ -n "${OPENCLI_CDP_PORT:-}" ] || [ -n "${OPENCLI_CDP_PROFILE:-}" ]; then
 return 0
 fi
 local def
 def="$(advisor_profile_default_name)"
 [ -n "$def" ] && advisor_profile_env "$def"
 return 0
}

# Export OPENCLI_CDP_PROFILE / OPENCLI_CDP_PORT for a named profile.
# Returns 1 when the name is unknown, so callers can fall back or fail.
advisor_profile_env() { # <name>
 local name="${1:-}" dir port
 [ -n "$name" ] || return 1
 dir="$(_profile_field "$name" dir)" || return 1
 port="$(_profile_field "$name" port)" || return 1
 [ -n "$dir" ] && [ -n "$port" ] || return 1
 export OPENCLI_CDP_PROFILE="$dir"
 export OPENCLI_CDP_PORT="$port"
 return 0
}

# Print `export` lines for `eval` (used by docs and manual workflows).
advisor_profile_print_env() { # <name>
 local name="${1:-}" dir port
 dir="$(_profile_field "$name" dir)" || _die "unknown profile '$name'"
 port="$(_profile_field "$name" port)" || _die "unknown profile '$name'"
 printf 'export OPENCLI_CDP_PROFILE=%q\n' "$dir"
 printf 'export OPENCLI_CDP_PORT=%q\n' "$port"
}

# --- registry mutation --------------------------------------------------

_registry_mutate() { # <python program reading REGISTRY on argv[1]>
 _have_python3 || _die "python3 is required to manage $REGISTRY"
 python3 - "$REGISTRY" "$@" <<'PY'
import json, os, sys, tempfile

path = sys.argv[1]
args = sys.argv[2:]

def load():
    if not os.path.exists(path):
        return {"version": 1, "default": "", "profiles": {}}
    try:
        with open(path) as fh:
            data = json.load(fh)
    except Exception:
        data = {"version": 1, "default": "", "profiles": {}}
    data.setdefault("profiles", {})
    data.setdefault("default", "")
    return data

def save(data):
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".cdp-profiles.", dir=directory)
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

op = args[0]
data = load()
profiles = data["profiles"]

if op == "add":
    name, port, directory = args[1], int(args[2]), args[3]
    if name in profiles:
        sys.stderr.write(f"advisor-profile: profile '{name}' already exists\n")
        sys.exit(1)
    for other, entry in profiles.items():
        if entry.get("port") == port:
            sys.stderr.write(f"advisor-profile: port {port} is already used by '{other}'\n")
            sys.exit(1)
    if not data["default"]:
        data["default"] = name
    profiles[name] = {"dir": directory, "port": port}
elif op == "remove":
    name = args[1]
    if name not in profiles:
        sys.stderr.write(f"advisor-profile: unknown profile '{name}'\n")
        sys.exit(1)
    if data["default"] == name:
        sys.stderr.write(f"advisor-profile: '{name}' is the default; run 'use' first\n")
        sys.exit(1)
    del profiles[name]
elif op == "use":
    name = args[1]
    if name not in profiles:
        sys.stderr.write(f"advisor-profile: unknown profile '{name}'\n")
        sys.exit(1)
    data["default"] = name
else:
    sys.stderr.write(f"advisor-profile: unknown op '{op}'\n")
    sys.exit(1)

save(data)
PY
}

_default_dir_for() { # <name>
 case "$1" in
 default|primary) printf '%s\n' "$HOME/.opencli/cdp-profile" ;;
 *) printf '%s\n' "$HOME/.opencli/cdp-profile-$1" ;;
 esac
}

# --- commands ------------------------------------------------------------

cmd_list() {
 if [ ! -f "$REGISTRY" ]; then
 echo "no registry at $REGISTRY"
 echo "add one with: advisor-profile.sh add <name> --port <n>"
 return 0
 fi
 local def name dir port
 def="$(_default_name)"
 printf '%-12s %-6s %-8s %s\n' "PROFILE" "PORT" "DEFAULT" "DIR"
 while IFS=$'\t' read -r name dir port; do
 [ -n "$name" ] || continue
 if [ "$name" = "$def" ]; then printf '%-12s %-6s %-8s %s\n' "$name" "$port" "*" "$dir"
 else printf '%-12s %-6s %-8s %s\n' "$name" "$port" "" "$dir"; fi
 done < <(_profile_names | while read -r n; do
 printf '%s\t%s\t%s\n' "$n" "$(_profile_field "$n" dir)" "$(_profile_field "$n" port)"
 done)
}

cmd_add() {
 local name="" port="" dir=""
 while [ "$#" -gt 0 ]; do
 case "$1" in
 --port) port="${2:-}"; shift 2 ;;
 --port=*) port="${1#--port=}"; shift ;;
 --dir) dir="${2:-}"; shift 2 ;;
 --dir=*) dir="${1#--dir=}"; shift ;;
 -*) _die "unknown flag '$1'" ;;
 *) [ -z "$name" ] && name="$1" || _die "unexpected argument '$1'"; shift ;;
 esac
 done
 [ -n "$name" ] || _die "usage: advisor-profile.sh add <name> --port <n> [--dir <path>]"
 [ -n "$port" ] || _die "add requires --port"
 case "$port" in ''|*[!0-9]*) _die "--port must be a number" ;; esac
 [ -n "$dir" ] || dir="$(_default_dir_for "$name")"
 _registry_mutate add "$name" "$port" "$dir" || exit 1
 echo "added profile '$name' (port $port, dir $dir)"
 if [ -z "$(_default_name)" ]; then
 echo "  (set as default)"
 fi
}

cmd_remove() {
 [ "$#" -eq 1 ] || _die "usage: advisor-profile.sh remove <name>"
 _registry_mutate remove "$1" || exit 1
 echo "removed profile '$1'"
}

cmd_use() {
 [ "$#" -eq 1 ] || _die "usage: advisor-profile.sh use <name>"
 _registry_mutate use "$1" || exit 1
 echo "default profile is now '$1'"
}

cmd_env() {
 [ "$#" -eq 1 ] || _die "usage: advisor-profile.sh env <name>"
 advisor_profile_print_env "$1"
}

# When sourced, only the functions above are wanted.
if [ "${BASH_SOURCE[0]}" != "$0" ]; then
 return 0 2>/dev/null || exit 0
fi

case "${1:-list}" in
 list) shift; cmd_list "$@" ;;
 add) shift; cmd_add "$@" ;;
 remove) shift; cmd_remove "$@" ;;
 use) shift; cmd_use "$@" ;;
 env) shift; cmd_env "$@" ;;
 -h|--help|help)
 sed -n '2,30p' "$0" ;;
 *) _die "unknown command '${1:-}'; try: list add remove use env" ;;
esac
