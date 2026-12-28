#!/usr/bin/env bash
# Report files whose estimated token count exceeds a limit.
#
# Used as a git pre-commit guard. It reads the file list only, never writes,
# never stages and never commits.
#
# Usage:
#   file-size-guard.sh [--limit N] [--chars-per-token N] [--mode off|warn|block]
#                       [--exclude GLOB]... [--all-tracked] [--verbose] [FILE]...
#
# With no FILE arguments, checks the files staged for commit, and measures the
# blob in the index, which is the content the commit would carry. With
# --all-tracked, checks every file git tracks, reading the working tree copy.
# That is the CI invocation: a clean checkout has nothing staged, so the
# staged mode would check no file at all.
#
# Token count is an estimate: characters divided by --chars-per-token (default
# 4), rounded up. It is not a real tokenizer. Characters, not bytes: a CJK
# file is about three bytes per character, so a byte count would trip the
# limit at a third of the intended size.
#
# Exit codes: 0 in off and warn modes; 1 in block mode when a file is over the
# limit; 2 on a usage or environment error. Off mode prints nothing at all.

set -euo pipefail

limit=5000
chars_per_token=4
mode=warn
verbose=0
all_tracked=0
excludes=()
files=()

# Report a missing option value and stop. The argument count is checked, not
# the next argument, so "--limit --mode warn" cannot swallow the flag.
need_value() {
  [ "$2" -ge 2 ] || { echo "$1 needs a value" >&2; exit 2; }
}

# Print a decimal integer, or fail. Leading zeros are stripped so the value
# is never read as octal by printf or by test -gt.
parse_uint() {
  local value="$1"
  case "$value" in ''|*[!0-9]*) return 1 ;; esac
  value="${value#"${value%%[!0]*}"}"
  [ -n "$value" ] || value=0
  [ "${#value}" -le 18 ] || return 1
  printf '%s' "$value"
}

while [ $# -gt 0 ]; do
  case "$1" in
    --limit) need_value "$1" "$#"; limit="$2"; shift 2 ;;
    --chars-per-token) need_value "$1" "$#"; chars_per_token="$2"; shift 2 ;;
    --mode) need_value "$1" "$#"; mode="$2"; shift 2 ;;
    --exclude) need_value "$1" "$#"; excludes+=("$2"); shift 2 ;;
    --all-tracked) all_tracked=1; shift ;;
    --verbose) verbose=1; shift ;;
    --) shift; files+=("$@"); break ;;
    -*) echo "unknown option: $1" >&2; exit 2 ;;
    *) files+=("$1"); shift ;;
  esac
done

case "$mode" in
  off|warn|block) ;;
  *) echo "--mode must be off, warn or block" >&2; exit 2 ;;
esac

limit=$(parse_uint "$limit") ||
  { echo "--limit must be a positive integer" >&2; exit 2; }
[ "$limit" -ge 1 ] || { echo "--limit must be at least 1" >&2; exit 2; }
chars_per_token=$(parse_uint "$chars_per_token") ||
  { echo "--chars-per-token must be a positive integer" >&2; exit 2; }
[ "$chars_per_token" -ge 1 ] ||
  { echo "--chars-per-token must be at least 1" >&2; exit 2; }

# Defaults: lock files, vendored trees, build output, generated files.
default_excludes=(
  '*.lock' '*.lockb' 'package-lock.json' 'pnpm-lock.yaml' 'yarn.lock'
  'bun.lock' 'Cargo.lock' 'poetry.lock' 'go.sum' 'composer.lock'
  'node_modules/*' 'vendor/*' 'dist/*' 'build/*' 'target/*'
  '*.min.js' '*.min.css' '*.map' '*.pb.go' '*.g.dart' '*.generated.*'
)

skip() {
  local path="$1" base pattern
  base="${path##*/}"
  for pattern in "${default_excludes[@]}" "${excludes[@]}"; do
    # Match the path as given, the path with any leading directory, and the
    # file name on its own, so a pattern works for relative and absolute paths.
    # shellcheck disable=SC2254
    case "$path" in $pattern) return 0 ;; esac
    # shellcheck disable=SC2254
    case "$path" in */$pattern) return 0 ;; esac
    # shellcheck disable=SC2254
    case "$base" in $pattern) return 0 ;; esac
  done
  return 1
}

# Count Unicode code points without depending on the locale. In UTF-8 every
# code point is one byte plus the continuation bytes (0x80-0xBF) that follow
# it, so deleting the continuation bytes leaves one byte per code point.
count_chars() {
  LC_ALL=C tr -d '\200-\277' <"$1" | wc -c | tr -d '[:space:]'
}

# A NUL byte means the file is binary; it has no meaningful token count.
count_nuls() {
  LC_ALL=C tr -cd '\000' <"$1" | wc -c | tr -d '[:space:]'
}

# Collect the file list: explicit arguments, else the staged set or every
# tracked file.
staged=0
root=""
list_file=""
blob_file=""
if [ ${#files[@]} -eq 0 ]; then
  if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "not inside a git work tree; pass files explicitly" >&2
    exit 2
  fi
  root=$(git rev-parse --show-toplevel) ||
    { echo "could not find the repository root" >&2; exit 2; }
  list_file=$(mktemp)
  trap 'rm -f "$list_file"' EXIT
  if [ "$all_tracked" -eq 1 ]; then
    list_cmd=(git ls-files -z)
  else
    list_cmd=(git diff --cached --name-only --diff-filter=ACMR -z)
    staged=1
  fi
  # The list goes to a file: a NUL separated list cannot be held in a shell
  # variable, and a failed listing must not look like an empty one.
  if ! "${list_cmd[@]}" >"$list_file"; then
    echo "could not list the files to check" >&2
    exit 2
  fi
  while IFS= read -r -d '' f; do
    files+=("$f")
  done <"$list_file"
  blob_file=$(mktemp)
  trap 'rm -f "$list_file" "$blob_file"' EXIT
fi

over=0
checked=0
for f in "${files[@]}"; do
  [ -n "$f" ] || continue
  if skip "$f"; then continue; fi

  path="$f"
  if [ "$staged" -eq 1 ]; then
    # Measure the blob in the index: that is the content the commit carries,
    # and it can differ from the copy in the working tree. The ":path" form
    # is relative to the repository root, like the staged file list.
    if git cat-file blob ":$f" >"$blob_file" 2>/dev/null; then
      path="$blob_file"
    else
      path="$root/$f"
    fi
  elif [ "$all_tracked" -eq 1 ]; then
    path="$root/$f"
  fi
  [ -f "$path" ] || continue

  if ! nuls=$(count_nuls "$path"); then
    printf 'cannot read %s\n' "$f" >&2
    exit 2
  fi
  [ "$nuls" -eq 0 ] || continue
  if ! chars=$(count_chars "$path"); then
    printf 'cannot read %s\n' "$f" >&2
    exit 2
  fi

  checked=$((checked + 1))
  tokens=$(( (chars + chars_per_token - 1) / chars_per_token ))
  if [ "$tokens" -gt "$limit" ]; then
    over=$((over + 1))
    if [ "$mode" != "off" ]; then
      printf '%s: about %d tokens (estimated) over the %d token limit\n' \
        "$f" "$tokens" "$limit" >&2
    fi
  fi
done

if [ "$mode" != "off" ] && [ "$verbose" -eq 1 ]; then
  printf 'file-size-guard: checked %d file(s), %d over the %d token limit\n' \
    "$checked" "$over" "$limit" >&2
fi

if [ "$over" -eq 0 ]; then
  exit 0
fi

if [ "$mode" = "off" ]; then
  exit 0
fi

if [ "$mode" = "block" ]; then
  printf '%d file(s) over the %d token limit.\n' "$over" "$limit" >&2
  exit 1
fi

printf '%d file(s) over the %d token limit (warning only).\n' "$over" "$limit" >&2
exit 0
