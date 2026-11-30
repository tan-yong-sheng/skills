#!/usr/bin/env python3
"""Decide whether this run may WRITE branch protection to a repository.

Reads a JSON description of the repo state on stdin and prints a verdict:
`ALLOW` or `REFUSE` plus one reason per line. Exit 0 = ALLOW, 4 = REFUSE.
It never writes anything; it is the preflight the skill must run before the
`gh api ... -X PUT` in step 2.

Required input fields (all strings; empty string means "unknown"):

  owner, repo            GitHub owner and repo name
  remote_url             `git remote get-url origin`
  authenticated_login    `gh api user --jq .login`
  default_branch         e.g. main
  has_ci                 "true" / "false" — does CI run at all
  detected_checks        comma-separated names from detect_checks.py
  protection_exists      "true" / "false"
  is_fork                "true" / "false"
  target_is_protected_branch_of_other_repo  "true" / "false"
  read_only_host         "true" / "false" — e.g. a macOS sandbox or CI runner

Refusal reasons are ordered most-serious first. Any refusal wins over any
allow.
"""
import json
import sys


def truthy(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def main():
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        print(f"REFUSE\n  invalid JSON input: {exc}")
        return 4
    if not isinstance(data, dict):
        print("REFUSE\n  input is not a JSON object")
        return 4

    def get(key):
        return data.get(key, "")

    checks = [c.strip() for c in str(get("detected_checks")).split(",") if c.strip()]
    reasons = []

    if truthy(get("read_only_host")):
        reasons.append("this host is read-only; write the protection payload from a machine with write access")
    if truthy(get("target_is_protected_branch_of_other_repo")):
        reasons.append("the target branch belongs to another repository; do not write across repos")
    if truthy(get("is_fork")):
        reasons.append("the repository is a fork; branch protection on a fork does not gate upstream")
    if not str(get("authenticated_login")).strip():
        reasons.append("no authenticated gh login; branch protection cannot be written")
    if str(get("remote_url")).strip() and str(get("authenticated_login")).strip():
        remote = str(get("remote_url")).strip()
        login = str(get("authenticated_login")).strip()
        if f"github.com/{login}/" not in remote and f"github.com:{login}/" not in remote:
            reasons.append(f"remote {remote} is not owned by the authenticated user {login}; ask before writing")
    if not truthy(get("has_ci")):
        reasons.append("the repo has no CI yet, so no check name can be required; install CI first")
    if not checks:
        reasons.append("no check names were detected; never invent a required check name")
    if truthy(get("protection_exists")) and not truthy(get("force")):
        reasons.append("branch protection already exists; changing it needs explicit approval")

    if reasons:
        print("REFUSE")
        for reason in reasons:
            print(f"  {reason}")
        return 4

    print("ALLOW")
    print(f"  repo: {get('owner')}/{get('repo')}")
    print(f"  branch: {get('default_branch')}")
    print(f"  required checks: {', '.join(checks)}")
    print(f"  authenticated as: {get('authenticated_login')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
