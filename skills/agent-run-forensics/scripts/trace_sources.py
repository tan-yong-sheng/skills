"""Session discovery, source adapters, and harness dispatch.

Finds candidate session files across harness homes, parses timestamps, and
routes a session file to the right harness parser through the ADAPTERS registry.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from trace_model import Session
from trace_parsers import (
    _read_lines, _parse_claude, _parse_codex, _parse_pi, PI_TOOL_ALIASES,
)

def detect_harness(path: Path) -> str:
    """Return the id of the adapter whose record shapes this transcript uses."""
    for i, obj in enumerate(_read_lines(path)):
        if not isinstance(obj, dict):
            continue
        for adapter in ADAPTERS.values():
            if adapter.detect(obj):
                return adapter.id
        if i > 20:
            break
    return "claude-code"


def parse_session(path, include_text: bool = True) -> Session | None:
    path = Path(path).expanduser()
    try:
        return ADAPTERS[detect_harness(path)].parse(path)
    except OSError:
        return None

# --------------------------------------------------------------------------- discovery

def parse_since(value: str | None):
    if not value:
        return None
    m = re.fullmatch(r"(\d+)\s*([hdw])", value.strip())
    if m:
        n, unit = int(m.group(1)), m.group(2)
        delta = {"h": timedelta(hours=n), "d": timedelta(days=n), "w": timedelta(weeks=n)}[unit]
        return datetime.now(timezone.utc) - delta
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        raise ValueError(f"--since must be like 36h, 7d, 2w or an ISO date, got {value!r}")


def parse_ts(ts: str | None):
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


# --------------------------------------------------------------------------- adapters
#
# Each SourceAdapter describes one agent harness whose on-disk transcripts this
# module reads: how to find its files, recognise its records, parse them, and
# (optionally) map its tool names onto the canonical names the effect rules
# know. Adding a harness means adding one adapter entry here.

def _mtime_sorted(files, since=None):
    out = []
    for f in files:
        try:
            mtime = datetime.fromtimestamp(f.stat().st_mtime, timezone.utc)
        except OSError:
            continue
        if since and mtime < since:
            continue
        out.append((mtime, f))
    out.sort(reverse=True)
    return [f for _, f in out]

def _claude_candidates(home: Path, include_subagents: bool):
    files = []
    proj = home / "projects"
    if proj.is_dir():
        files += proj.glob("*/*.jsonl")
        if include_subagents:
            files += proj.glob("*/*/subagents/*.jsonl")
    return files

def _codex_candidates(home: Path, include_subagents: bool):
    files = []
    for sub in ("sessions", "archived_sessions"):
        d = home / sub
        if d.is_dir():
            files += d.rglob("rollout-*.jsonl")
    return files

def _pi_candidates(home: Path, include_subagents: bool):
    d = home / "sessions"
    return list(d.rglob("*.jsonl")) if d.is_dir() else []

def _detect_claude(obj) -> bool:
    return bool(obj.get("sessionId") or obj.get("session_id") or
                obj.get("type") in ("user", "assistant", "system"))

def _detect_codex(obj) -> bool:
    return obj.get("type") in ("session_meta", "response_item", "event_msg", "turn_context")

def _detect_pi(obj) -> bool:
    return (obj.get("type") == "session" or
            (obj.get("type") == "message" and isinstance(obj.get("message"), dict)))

@dataclass(frozen=True)
class SourceAdapter:
    """One agent harness whose on-disk session transcripts can be read."""
    id: str                  # harness label stored on Session.harness
    flag: str                # home-dir CLI flag suffix, e.g. "claude-home"
    name: str                # human name for help text
    home_env: str | None     # env var overriding default_home
    default_home: str        # default home dir
    detect: Callable         # (obj: dict) -> bool
    parse: Callable          # (path: Path) -> Session | None
    candidates: Callable     # (home: Path, include_subagents: bool) -> list[Path]
    tool_alias: dict = field(default_factory=dict)

    def home(self) -> Path:
        override = os.environ.get(self.home_env) if self.home_env else None
        return Path(override or self.default_home).expanduser()

ADAPTERS = {
    "claude-code": SourceAdapter(
        id="claude-code", flag="claude-home", name="Claude Code",
        home_env="CLAUDE_CONFIG_DIR", default_home="~/.claude",
        detect=_detect_claude, parse=_parse_claude, candidates=_claude_candidates),
    "codex": SourceAdapter(
        id="codex", flag="codex-home", name="Codex CLI",
        home_env="CODEX_HOME", default_home="~/.codex",
        detect=_detect_codex, parse=_parse_codex, candidates=_codex_candidates),
    "pi": SourceAdapter(
        id="pi", flag="pi-home", name="Pi",
        home_env="PI_CODING_AGENT_DIR", default_home="~/.pi/agent",
        detect=_detect_pi, parse=_parse_pi, candidates=_pi_candidates,
        tool_alias=PI_TOOL_ALIASES),
}

def adapter_homes() -> dict:
    return {ad.id: ad.home() for ad in ADAPTERS.values()}

def home_dest(adapter: SourceAdapter) -> str:
    return adapter.flag.replace("-", "_")

def homes_from_args(args) -> dict:
    homes = {}
    for ad in ADAPTERS.values():
        val = getattr(args, home_dest(ad), None)
        if val:
            homes[ad.id] = Path(val).expanduser()
    return homes

def candidate_files(homes: dict, include_subagents: bool, since=None):
    files = []
    for ad in ADAPTERS.values():
        home = homes.get(ad.id)
        if home is not None:
            files += ad.candidates(home, include_subagents)
    return _mtime_sorted(files, since)


def default_repo(start: str | None = None) -> str:
    """The git top level of the current directory, or the directory itself."""
    start = os.path.realpath(start or os.getcwd())
    d = start
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return start
        d = parent


def repo_matches(cwd: str | None, repo: str | None) -> bool:
    if not repo:
        return True
    if not cwd:
        return False
    a, b = os.path.realpath(cwd), os.path.realpath(repo)
    return a == b or a.startswith(b.rstrip("/") + "/")


def resolve_session(args) -> Session:
    """--trace PATH, --session ID (prefix ok) or --latest, shared by the CLIs."""
    if getattr(args, "trace", None):
        sess = parse_session(args.trace)
        if sess is None:
            raise FileNotFoundError(f"no readable session records in {args.trace}")
        return sess
    homes = homes_from_args(args)
    files = candidate_files(homes, include_subagents=True)
    if getattr(args, "session", None):
        for f in files:
            if f.stem.startswith(args.session) or args.session in f.stem:
                sess = parse_session(f)
                if sess:
                    return sess
        for f in files:   # the id inside the file can differ from the filename
            sess = parse_session(f)
            if sess and sess.id.startswith(args.session):
                return sess
        raise FileNotFoundError(f"no session matching {args.session!r} under {', '.join(str(h) for h in homes.values())}")
    repo = default_repo(getattr(args, "repo", None))
    for f in files:
        sess = parse_session(f)
        if sess and not sess.subagent and repo_matches(sess.cwd, repo):
            return sess
    raise FileNotFoundError(f"no session recorded for {repo} under {', '.join(str(h) for h in homes.values())}")


def add_source_args(p):
    defaults = adapter_homes()
    src = p.add_argument_group("which run")
    src.add_argument("--trace", metavar="PATH", help="a session JSONL file (any supported harness)")
    src.add_argument("--session", metavar="ID", help="session id or prefix; searched under the homes below")
    src.add_argument("--latest", action="store_true", help="newest main session recorded for --repo (default)")
    src.add_argument("--repo", metavar="DIR", help="repo whose sessions --latest considers (default: cwd)")
    for ad in ADAPTERS.values():
        src.add_argument(f"--{ad.flag}", dest=home_dest(ad), default=str(defaults[ad.id]),
                         help=f"{ad.name} home dir (default {defaults[ad.id]})")


