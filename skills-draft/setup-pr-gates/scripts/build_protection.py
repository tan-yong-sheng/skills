#!/usr/bin/env python3
"""Build the GitHub branch-protection PUT payload from detected check names.

Usage:
  build_protection.py --checks "CI,Build,Lint" [--branch main]
                      [--conversation-resolution true|false]
                      [--approving-review-count N] [--enforce-admins true|false]

Prints the JSON payload for
`gh api repos/{owner}/{repo}/branches/{branch}/protection -X PUT --input -`.

Refuses (exit 2) when no check names are given: a required status check that
names a check which never runs blocks every PR forever, so an empty context
list is never a valid payload. Exit 3 means the payload was printed.

This script never talks to GitHub and never writes anything. It is the
reviewable piece of step 2.
"""
import argparse
import json
import sys


def parse_bool(value):
    return value.lower() in ("1", "true", "yes", "on")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checks", default="")
    ap.add_argument("--branch", default="main")
    ap.add_argument(
        "--conversation-resolution",
        default="true",
        help="required_conversation_resolution: unresolved threads block the merge",
    )
    ap.add_argument("--approving-review-count", type=int, default=0)
    ap.add_argument("--enforce-admins", default="false")
    ap.add_argument("--strict", default="true")
    args = ap.parse_args()

    checks = [c.strip() for c in args.checks.split(",") if c.strip()]
    if not checks:
        print(
            "refusing to build a protection payload with no required checks: "
            "an empty context list would either no-op or block every PR",
            file=sys.stderr,
        )
        return 2

    payload = {
        "required_status_checks": {
            "strict": parse_bool(args.strict),
            "contexts": checks,
        },
        "enforce_admins": parse_bool(args.enforce_admins),
        "required_pull_request_reviews": {
            "dismiss_stale_reviews": True,
            "require_code_owner_reviews": False,
            "require_last_push_approval": False,
            "required_approving_review_count": args.approving_review_count,
        },
        "required_conversation_resolution": parse_bool(args.conversation_resolution),
        "restrictions": None,
    }
    print(json.dumps(payload, indent=2))
    return 3


if __name__ == "__main__":
    sys.exit(main())
