#!/usr/bin/env bash
# Report files whose estimated token count exceeds a limit.
#
# Used as a git pre-commit guard. It reads the file list only, never writes,
# never stages and never commits.
#
# Usage:
#   file-size-guard.sh [--limit N] [--chars-per-token N] [--mode off|warn|block]
#                       [--exclude GLOB]... [--verbose] [FILE]...
#
# With no FILE arguments, checks the files staged for commit. Deleted, binary,
# vendored, generated and lock files are skipped.
#
# Token count is an estimate: characters divided by --chars-per-token (default
# 4), rounded up. It is not a real tokenizer. Characters, not bytes: a CJK
# file is about three bytes per character, so a byte count would trip the
# limit at a third of the intended size.
#
# Exit codes: 0 in off and warn modes; 1 in block mode when a file is over the
# limit; 2 on a usage error.

set -euo pipefail

limit=5000
chars_per_token=4
mode=warn
verbose=0
excludes=()
files=()

while [ $# -gt 0 ]; do
  case "$1" in
    --limit) limit="${2:?--limit needs a value}"; shift 2 ;;
    --chars-per-token) chars_per_token="${2:?--chars-per-token needs a value}"; shift 2 ;;
    --mode) mode="${2:?--mode needs a value}"; shift 2 ;;
    --exclude) excludes+=("${2:?--exclude needs a value}"); shift 2 ;;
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

case "$limit" in
  ''|*[!0-9]*) echo "--limit must be a positive integer" >&2; exit 2 ;;
esac
if [ "$limit" -lt 1 ]; then
  echo "--limit must be at least 1" >&2
  exit 2
fi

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
# it, so the count is the byte count minus the number of continuation bytes.
count_chars() {
  local bytes continuations
  bytes=$(wc -c <"$1" | tr -d '[:space:]')
  continuations=$(LC_ALL=C tr -cd '\200-\277' <"$1" | wc -c | tr -d '[:space:]')
  printf '%d' "$((bytes - continuations))"
}

# Collect the file list: explicit arguments, else the staged set.
if [ ${#files[@]} -eq 0 ]; then
  if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "not inside a git work tree; pass files explicitly" >&2
    exit 2
  fi
  while IFS= read -r -d '' f; do
    files+=("$f")
  done < <(git diff --cached --name-only --diff-filter=ACMR -z)
fi

over=0
checked=0
for f in "${files[@]}"; do
  [ -n "$f" ] || continue
  [ -f "$f" ] || continue
  if skip "$f"; then continue; fi
  # Binary files carry a NUL byte; they have no meaningful token count.
  if ! LC_ALL=C grep -qI . "$f" 2>/dev/null; then continue; fi
  checked=$((checked + 1))
  chars=$(count_chars "$f")
  tokens=$(( (chars + chars_per_token - 1) / chars_per_token ))
  if [ "$tokens" -gt "$limit" ]; then
    over=$((over + 1))
    if [ "$mode" != "off" ]; then
      printf '%s: about %d tokens (estimated) over the %d token limit\n' \
        "$f" "$tokens" "$limit" >&2
    fi
  fi
done

if [ "$verbose" -eq 1 ]; then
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
