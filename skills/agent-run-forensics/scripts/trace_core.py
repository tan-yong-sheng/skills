"""Shared parser for agent-run-forensics.

This module is a facade: the implementation is split by responsibility into
trace_model / trace_effects / trace_parsers / trace_sources / trace_sample.
Everything the CLIs used from the original single-file module is re-exported
here, so `import trace_core as core` keeps working unchanged.
"""
from __future__ import annotations

import re  # noqa: F401  (core.re is part of the public surface)

from trace_model import *  # noqa: F401,F403
from trace_effects import *  # noqa: F401,F403
from trace_parsers import *  # noqa: F401,F403
from trace_sources import *  # noqa: F401,F403
from trace_sample import *  # noqa: F401,F403

# Private-by-convention names the CLIs still reach through the facade.
from trace_parsers import _read_lines, _finish_tool, _harness_diff  # noqa: F401
from trace_sources import (  # noqa: F401
    _mtime_sorted, _claude_candidates, _codex_candidates, _pi_candidates,
    _detect_claude, _detect_codex, _detect_pi,
)

if __name__ == "__main__":
    import argparse
    import sys
    import tempfile
    ap = argparse.ArgumentParser(description="Shared trace parser for agent-run-forensics (a library; "
                                 "use trace_finder.py, trace_timeline.py or claim_checker.py). "
                                 "With --trace or --sample, prints the parsed steps as JSON.")
    ap.add_argument("--trace", help="parse this session JSONL")
    ap.add_argument("--sample", action="store_true", help="parse the built-in fictional session")
    ap.add_argument("--output", choices=("json",), default="json")
    a = ap.parse_args()
    if not a.trace and not a.sample:
        ap.print_help()
        sys.exit(0)
    with tempfile.TemporaryDirectory() as d:
        sess = parse_session(a.trace or write_sample(d))
        if sess is None:
            print("no readable session records", file=sys.stderr)
            sys.exit(3)
        print(json.dumps({"session": sess.summary(), "steps": [st.as_dict() for st in sess.steps]}, indent=2))
