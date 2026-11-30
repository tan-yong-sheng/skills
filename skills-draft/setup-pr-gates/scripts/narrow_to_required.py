#!/usr/bin/env python3
"""Narrow detected check names to the ones branch protection actually requires.

Usage:
  narrow_to_required.py --check-runs FILE [--required-contexts FILE]

`--required-contexts` is the JSON from
`gh api repos/{owner}/{repo}/branches/{branch}/protection` (the
`required_status_checks.contexts` array).

Behavior:
- With no required-contexts file: print every detected name (first-time repo).
- With one: print the intersection (detected AND required). Names that are
  required by protection but were not seen in this commit's check runs are
  printed to stderr as MISSING and the exit code is 5, because requiring a
  check that never runs blocks every PR forever.
- Exit 0 on success, 2 on bad input, 5 when a required check did not run.
"""
import argparse
import json
import sys


def load(path):
    try:
        with open(path) as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read {path}: {exc}", file=sys.stderr)
        raise SystemExit(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-runs", required=True)
    ap.add_argument("--required-contexts")
    args = ap.parse_args()

    data = load(args.check_runs)
    if not isinstance(data, dict) or "check_runs" not in data:
        print("error: response has no check_runs array", file=sys.stderr)
        return 2
    detected = sorted({r["name"] for r in data["check_runs"] if isinstance(r, dict) and "name" in r})

    if not args.required_contexts:
        for name in detected:
            print(name)
        return 0

    protection = load(args.required_contexts)
    if isinstance(protection, dict):
        contexts = (protection.get("required_status_checks") or {}).get("contexts") or []
    elif isinstance(protection, list):
        contexts = protection
    else:
        print("error: cannot read required contexts", file=sys.stderr)
        return 2

    required = [c for c in contexts if c]
    missing = [c for c in required if c not in detected]
    for name in required:
        if name in detected:
            print(name)
    for name in missing:
        print(f"MISSING required check did not run on this commit: {name}", file=sys.stderr)
    return 5 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
