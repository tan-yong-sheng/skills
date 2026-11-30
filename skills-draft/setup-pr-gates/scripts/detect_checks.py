#!/usr/bin/env python3
"""Detect required check names from a GitHub check-runs API response.

Reads the JSON from stdin (the response of
`gh api repos/{owner}/{repo}/commits/{sha}/check-runs`) and prints one check
name per line, sorted and deduplicated. Exits 2 if the input is not valid JSON
or has no check_runs array, so the caller can distinguish "no CI" from "bad
input".

The skill says: "Use the names of the *required* jobs, not every job." This
script cannot know which jobs are required by branch protection — that is a
human/gh-api decision. It only extracts and normalizes the names so the agent
does not invent or mistype them.
"""
import json
import sys


def main():
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        print(f"error: invalid JSON: {exc}", file=sys.stderr)
        return 2
    if not isinstance(data, dict) or "check_runs" not in data:
        print("error: response has no check_runs array", file=sys.stderr)
        return 2
    runs = data["check_runs"]
    if not isinstance(runs, list):
        print("error: check_runs is not a list", file=sys.stderr)
        return 2
    names = sorted({r["name"] for r in runs if isinstance(r, dict) and "name" in r})
    for name in names:
        print(name)
    return 0 if names else 3  # 3 = no checks found (repo has no CI yet)


if __name__ == "__main__":
    sys.exit(main())
