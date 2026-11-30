"""Trace data model and secret redaction for agent-run-forensics.

Constants, the Effect/Step/Session records, and the always-on redaction that
runs before any tool text leaves the parsers.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_FILE_BYTES = 64 * 1024 * 1024
RESULT_KEEP = 4000          # characters of each tool result kept in memory
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "str_replace_based_edit_tool"}
READ_TOOLS = {"Read", "NotebookRead"}
SEARCH_TOOLS = {"Grep", "Glob", "LS"}
SHELL_TOOLS = {"Bash", "shell", "local_shell", "exec_command", "container.exec", "BashOutput"}

# --------------------------------------------------------------------------- redaction

REDACTION_PATTERNS = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)")),
    ("aws-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{16,}")),
    ("openai-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("stripe-key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{16,}")),
    ("google-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("npm-token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}")),
    ("bearer-token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._+/=-]{16,}")),
    ("url-credential", re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^\s/'\"@:]+:[^\s'\"@/]+@")),
    ("env-secret", re.compile(
        r"(?i)\b([A-Z0-9_]*(?:API_?KEY|SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL)S?)(\s*[=:]\s*)['\"]?[^\s'\"]{8,}")),
]


def redact(text: str, counter: dict | None = None) -> str:
    """Replace secret-shaped substrings with [REDACTED:<label>]. Always on."""
    if not text:
        return text
    for label, pattern in REDACTION_PATTERNS:
        def _sub(m, _label=label):
            if "[REDACTED:" in m.group(0):
                return m.group(0)
            if counter is not None:
                counter[_label] = counter.get(_label, 0) + 1
            if _label == "env-secret":
                return m.group(1) + m.group(2) + f"[REDACTED:{_label}]"
            return f"[REDACTED:{_label}]"
        text = pattern.sub(_sub, text)
    return text


# --------------------------------------------------------------------------- data model

@dataclass
class Effect:
    path: str
    kind: str        # write | read | delete | move
    basis: str       # recorded | inferred
    rule: str        # what recorded it, or the rule that inferred it


@dataclass
class Step:
    n: int
    ts: str | None
    role: str                 # user | assistant | tool
    tool: str | None = None
    call_id: str | None = None
    target: str = ""          # file path, command or query, redacted
    text: str = ""            # user/assistant text, or the tool result, redacted
    args: dict = field(default_factory=dict)
    status: str = ""          # ok | error | no-result | "" for text steps
    exit_code: int | None = None
    exit_basis: str = ""      # recorded | inferred | ""
    effects: list = field(default_factory=list)
    turn: int = 0             # index of the assistant message that issued it
    stated: str = ""          # assistant text in the same message (its reason at the time)
    output_fail: bool = False  # exited 0, but its output reports failures (e.g. `pytest | tail`)

    def as_dict(self) -> dict:
        d = {
            "step": self.n, "ts": self.ts, "role": self.role, "tool": self.tool,
            "target": self.target, "status": self.status or None,
            "exit_code": self.exit_code, "exit_basis": self.exit_basis or None,
            "effects": [vars(e) for e in self.effects],
        }
        if self.output_fail:
            d["output_reports_failure"] = True
        if self.role != "tool":
            d["text"] = self.text
        else:
            d["result"] = self.text[:600]
            if self.stated:
                d["stated_reason"] = self.stated[:400]
        return d


@dataclass
class Session:
    id: str
    path: str
    harness: str
    cwd: str | None = None
    started: str | None = None
    ended: str | None = None
    subagent: bool = False
    steps: list = field(default_factory=list)
    redactions: dict = field(default_factory=dict)

    @property
    def tool_steps(self):
        return [s for s in self.steps if s.role == "tool"]

    def summary(self) -> dict:
        tools = self.tool_steps
        written = sorted({e.path for s in tools for e in s.effects if e.kind in ("write", "delete", "move")})
        first_user = next((s.text for s in self.steps if s.role == "user" and not s.text.lstrip().startswith("<")), "")
        return {
            "session": self.id, "harness": self.harness, "path": self.path, "cwd": self.cwd,
            "started": self.started, "ended": self.ended, "subagent": self.subagent,
            "tool_calls": len(tools), "errors": sum(1 for s in tools if s.status == "error" or s.output_fail),
            "files_written": written, "first_prompt": first_user[:160],
            "redactions": self.redactions,
        }


