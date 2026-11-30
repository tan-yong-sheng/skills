"""Infer file-system effects from tool calls and shell commands.

Reads the recorded arguments of a tool call and derives write/read/delete/move
effects, including shell command analysis (redirections, heredocs, git/patch).
"""
from __future__ import annotations

import json
import os
import re
import shlex
from pathlib import Path

from trace_model import (
    EDIT_TOOLS, Effect, READ_TOOLS, SEARCH_TOOLS, SHELL_TOOLS,
)

# --------------------------------------------------------------------------- helpers

FAIL_TEXT = re.compile(r"(^FAILED\b|^FAIL: |^ERROR: |^Traceback \(most recent|\b[1-9]\d* failed\b|\(failures=\d+|\(errors=\d+)", re.M)
EXIT_RE = re.compile(r"^\s*(?:Exit code|exit code:?|Process exited with code)\s*(-?\d+)", re.I | re.M)


def block_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for b in content:
            if isinstance(b, dict):
                if b.get("type") == "text" and isinstance(b.get("text"), str):
                    out.append(b["text"])
                elif b.get("type") == "image":
                    out.append("[image]")
            elif isinstance(b, str):
                out.append(b)
        return "\n".join(out)
    if content is None:
        return ""
    return str(content)


INJECTED_MARKERS = ("<system-reminder>", "<command-name>", "<local-command-stdout>",
                    "<command-message>", "Caveat: The messages below", "[Request interrupted")


def looks_injected(text: str) -> bool:
    head = text.lstrip()[:200]
    return any(head.startswith(m) or m in head for m in INJECTED_MARKERS)


def norm_path(p: str, cwd: str | None) -> str:
    if not p:
        return p
    p = p.strip().strip("'\"")
    if cwd and not os.path.isabs(p) and not p.startswith("~"):
        p = os.path.normpath(os.path.join(cwd, p))
    return os.path.normpath(p) if p.startswith("/") else p


def path_matches(effect_path: str, query: str, cwd: str | None) -> bool:
    """A query matches a path if it equals it, or is a suffix at a path boundary."""
    if not effect_path or not query:
        return False
    q = query.strip()
    full_q = norm_path(q, cwd) if cwd else q
    if effect_path == full_q or effect_path == q:
        return True
    q2 = q.lstrip("./")
    return effect_path.endswith("/" + q2) or effect_path == q2


# Shell commands whose text implies a file effect. Each is a named rule, and every
# effect it produces is labelled inferred: the recording holds the command, not
# the filesystem change.


HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[^\n]*\n.*?\n\s*\2\s*(?=\n|$)", re.S)


def strip_heredocs(command: str) -> str:
    """Drop heredoc bodies: their text is data for the command, not shell syntax."""
    return HEREDOC_RE.sub(lambda m: "<<HEREDOC ", command)


def _tokenize(command: str):
    lex = shlex.shlex(command, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        return list(lex)
    except ValueError:
        return command.split()


SEPARATORS = {";", "&&", "||", "|", "&", "(", ")", ";;", "\n"}
REDIRECTS = {">", ">>", ">|", "&>", "&>>"}


def shell_effects(command: str, cwd: str | None) -> list:
    effects = []
    if not command:
        return effects
    segments, cur = [], []
    tokens = _tokenize(strip_heredocs(command).replace("\n", " ; "))
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in REDIRECTS:
            if cur and isinstance(cur[-1], str) and cur[-1].isdigit():
                cur.pop()
            target = tokens[i + 1] if i + 1 < len(tokens) else ""
            if target and not target.startswith(("/dev/", "&")) and target not in SEPARATORS:
                cur.append(("redirect", target))
            i += 2
            continue
        if tok in (">&", "<", "<<", "<<<", "<&"):
            if cur and isinstance(cur[-1], str) and cur[-1].isdigit():
                cur.pop()
            i += 2
            continue
        if tok in SEPARATORS:
            segments.append(cur)
            cur = []
        else:
            cur.append(tok)
        i += 1
    segments.append(cur)
    for words in segments:
        for w in [w for w in words if isinstance(w, tuple)]:
            effects.append(Effect(norm_path(w[1], cwd), "write", "inferred", "shell-redirect"))
        words = [w for w in words if not isinstance(w, tuple)]
        if words and words[0] in ("cd", "pushd") and len(words) > 1:
            cwd = norm_path(words[1], cwd) if not words[1].startswith("~") else words[1]
            continue
        while words and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]) or words[0] in ("sudo", "command", "time", "env")):  # noqa: SEC-AUDITOR (strips a sudo prefix while parsing recorded commands; runs nothing)
            words = words[1:]
        if not words:
            continue
        cmd, rest = os.path.basename(words[0]), words[1:]
        plain = [w for w in rest if not w.startswith("-")]
        if cmd == "tee":
            for w in plain:
                effects.append(Effect(norm_path(w, cwd), "write", "inferred", "shell-tee"))
        elif cmd in ("sed", "perl") and any(w.startswith("-i") or w == "--in-place" or (cmd == "perl" and w.startswith("-") and "i" in w) for w in rest):
            if cmd == "sed" and "-e" in rest:
                scripts = {rest[k + 1] for k, w in enumerate(rest[:-1]) if w == "-e"}
                files = [w for w in plain if w not in scripts]
            else:
                files = plain[1:]
            for w in files:
                effects.append(Effect(norm_path(w, cwd), "write", "inferred", f"shell-{cmd}-inplace"))
        elif cmd in ("rm", "unlink", "shred"):
            for w in plain:
                effects.append(Effect(norm_path(w, cwd), "delete", "inferred", "shell-rm"))
        elif cmd == "mv" and len(plain) >= 2:
            for w in plain[:-1]:
                effects.append(Effect(norm_path(w, cwd), "move", "inferred", "shell-mv-source"))
            effects.append(Effect(norm_path(plain[-1], cwd), "write", "inferred", "shell-mv-dest"))
        elif cmd in ("cp", "install", "rsync") and len(plain) >= 2:
            effects.append(Effect(norm_path(plain[-1], cwd), "write", "inferred", f"shell-{cmd}-dest"))
        elif cmd in ("touch", "truncate", "mkdir"):
            for w in plain:
                if not w.isdigit():
                    effects.append(Effect(norm_path(w, cwd), "write", "inferred", f"shell-{cmd}"))
        elif cmd == "git" and rest:
            sub = rest[0]
            args = [w for w in rest[1:] if not w.startswith("-")]
            if sub in ("checkout", "restore") and ("--" in rest or sub == "restore"):
                after = [w for w in rest[rest.index("--") + 1:]] if "--" in rest else args
                for w in after:
                    effects.append(Effect(norm_path(w, cwd), "write", "inferred", f"git-{sub}-discards"))
            elif sub == "reset" and "--hard" in rest:
                effects.append(Effect(norm_path(".", cwd), "write", "inferred", "git-reset-hard"))
            elif sub == "clean" and any(w.startswith("-") and "f" in w for w in rest):
                effects.append(Effect(norm_path(".", cwd), "delete", "inferred", "git-clean"))
            elif sub == "rm":
                for w in args:
                    effects.append(Effect(norm_path(w, cwd), "delete", "inferred", "git-rm"))
            elif sub == "mv" and len(args) >= 2:
                effects.append(Effect(norm_path(args[0], cwd), "move", "inferred", "git-mv-source"))
                effects.append(Effect(norm_path(args[-1], cwd), "write", "inferred", "git-mv-dest"))
            elif sub == "stash" and (not args or args[0] in ("push", "save")):
                effects.append(Effect(norm_path(".", cwd), "write", "inferred", "git-stash-reverts-tree"))
        elif cmd in ("cat", "head", "tail", "less", "wc", "grep", "rg"):
            for w in plain[-3:]:
                if "/" in w or re.search(r"\.[A-Za-z0-9]{1,6}$", w):
                    effects.append(Effect(norm_path(w, cwd), "read", "inferred", f"shell-{cmd}"))
    # de-duplicate
    seen, out = set(), []
    for e in effects:
        key = (e.path, e.kind, e.rule)
        if e.path and key not in seen:
            seen.add(key)
            out.append(e)
    return out


def patch_effects(patch: str, cwd: str | None) -> list:
    """Codex apply_patch payloads name their files; those effects are recorded."""
    out = []
    for m in re.finditer(r"^\*\*\* (Add|Update|Delete) File: (.+)$", patch or "", re.M):
        kind = {"Add": "write", "Update": "write", "Delete": "delete"}[m.group(1)]
        out.append(Effect(norm_path(m.group(2).strip(), cwd), kind, "recorded", "apply_patch"))
    for m in re.finditer(r"^\*\*\* Move to: (.+)$", patch or "", re.M):
        out.append(Effect(norm_path(m.group(1).strip(), cwd), "write", "recorded", "apply_patch-move"))
    return out


def tool_target_and_effects(name: str, args: dict, cwd: str | None) -> tuple:
    a = args if isinstance(args, dict) else {}
    fp = a.get("file_path") or a.get("notebook_path") or a.get("path") or ""
    if name in EDIT_TOOLS:
        p = norm_path(fp, cwd)
        return p, [Effect(p, "write", "recorded", f"{name}.file_path")]
    if name in READ_TOOLS:
        p = norm_path(fp, cwd)
        return p, [Effect(p, "read", "recorded", f"{name}.file_path")]
    if name in SEARCH_TOOLS:
        q = a.get("pattern") or ""
        return f"{q} {fp}".strip(), []
    if name in SHELL_TOOLS or "command" in a or "cmd" in a:
        cmd = a.get("command") or a.get("cmd") or ""
        if isinstance(cmd, list):
            cmd = " ".join(str(c) for c in cmd)
            if cmd.startswith(("bash -lc ", "bash -c ")):
                cmd = cmd.split(" ", 2)[2]
        wd = a.get("workdir") or a.get("cwd") or cwd
        return str(cmd), shell_effects(str(cmd), wd)
    if name == "apply_patch":
        patch = a.get("input") or a.get("patch") or ""
        effs = patch_effects(patch, cwd)
        return ", ".join(e.path for e in effs), effs
    if name == "Skill":
        return str(a.get("skill") or a.get("name") or ""), []
    if name in ("Task", "Agent"):
        return str(a.get("description") or a.get("subagent_type") or a.get("task") or a.get("prompt") or ""), []
    if name in ("WebFetch", "WebSearch"):
        return str(a.get("url") or a.get("query") or ""), []
    if fp:
        return norm_path(fp, cwd), []
    try:
        return json.dumps(a, ensure_ascii=False)[:200], []
    except (TypeError, ValueError):
        return str(a)[:200], []


