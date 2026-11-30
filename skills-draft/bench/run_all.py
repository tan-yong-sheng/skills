#!/usr/bin/env python3
"""Run every skill's bench harness and print one summary table.

Usage: python3 bench/run_all.py [--json]

Each skill owns its own harness under <skill>/.bench/. The convention:

  <skill>/.bench/cases.json   the case list
  <skill>/.bench/run_eval.py  the runner; exit 0 iff every case passes
  <skill>/.bench/REPORT.md    the last generated report

A skill with no harness is reported as "no bench" and does not fail the run.
The point of this script is one place that answers "do the skills still pass
their own checks?", instead of three places that each answer it for one skill.

Exit 0 iff every skill that HAS a harness passed.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ["agent-run-forensics", "issue-pr-triage", "setup-pr-gates"]


def run_skill(name):
    bench = ROOT / name / ".bench"
    runner = bench / "run_eval.py"
    if not runner.exists():
        return {"skill": name, "status": "no bench", "detail": ""}
    started = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, str(runner)], capture_output=True, text=True, timeout=1800
        )
    except subprocess.TimeoutExpired:
        return {"skill": name, "status": "FAIL", "detail": "timeout", "seconds": 1800}
    elapsed = round(time.time() - started, 1)
    detail = ""
    for line in proc.stdout.splitlines():
        if line.startswith("- cases:"):
            detail = line.split(":", 1)[1].strip()
            break
    if not detail:
        detail = (proc.stdout.strip().splitlines() or ["no report"])[-1][:120]
    return {
        "skill": name,
        "status": "PASS" if proc.returncode == 0 else "FAIL",
        "detail": detail,
        "seconds": elapsed,
        "exit": proc.returncode,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    results = [run_skill(name) for name in SKILLS]
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print("# bench summary")
        print()
        print("| skill | result | cases | s |")
        print("|---|---|---|---|")
        for r in results:
            print(f"| {r['skill']} | {r['status']} | {r['detail']} | {r.get('seconds', '-')} |")
    failed = [r for r in results if r["status"] == "FAIL"]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
