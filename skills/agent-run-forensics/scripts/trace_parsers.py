"""Per-harness session parsers (claude-code, codex, pi).

Each parser turns one harness's JSONL session log into Session/Step records,
applying redaction and effect inference. Harness detection and dispatch live
in trace_sources.py.
"""
from __future__ import annotations

import json
from pathlib import Path

from trace_model import (
    MAX_FILE_BYTES, RESULT_KEEP, SHELL_TOOLS, Session, Step, Effect,
    redact,
)
from trace_effects import (
    FAIL_TEXT, EXIT_RE, block_text, looks_injected, tool_target_and_effects,
)

# --------------------------------------------------------------------------- parsers

def _read_lines(path: Path):
    with open(path, "rb") as fh:
        raw = fh.read(MAX_FILE_BYTES).decode("utf-8", errors="replace")
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(obj, dict):
            yield obj



def _finish_tool(step: Step, result_text: str, is_error, counter: dict):
    step.text = redact(result_text[:RESULT_KEEP], counter)
    m = EXIT_RE.search(result_text[:300])
    if m:
        step.exit_code, step.exit_basis = int(m.group(1)), "recorded"
        step.status = "ok" if step.exit_code == 0 else "error"
    elif is_error is True:
        step.status = "error"
    elif is_error is False:
        step.status = "ok"
        if step.tool in SHELL_TOOLS:
            # Claude Code sets is_error on a non-zero exit, so false means exit 0.
            step.exit_code, step.exit_basis = 0, "recorded"
    else:
        step.status = "ok"
    if step.status == "ok" and step.tool in SHELL_TOOLS and FAIL_TEXT.search(result_text[:RESULT_KEEP]):
        step.output_fail = True
    if step.status == "error":
        # A failed Edit/Write did not write; keep the effect but mark it.
        for e in step.effects:
            if e.kind == "write" and e.basis == "recorded":
                e.rule += " (tool reported error: not applied)"


def _harness_diff(step: Step, tur):
    """Claude Code attaches `bashEditDiff` when a shell command changed a file it was
    tracking. That is the harness's own record, so it upgrades an inferred write."""
    if not isinstance(tur, dict):
        return
    files = (tur.get("bashEditDiff") or {}).get("files") if isinstance(tur.get("bashEditDiff"), dict) else None
    for f in files or []:
        fp = f.get("filePath") if isinstance(f, dict) else None
        if not fp:
            continue
        for e in step.effects:
            if e.path == fp and e.kind == "write":
                e.basis, e.rule = "recorded", "harness bashEditDiff (shell text: " + e.rule + ")"
                break
        else:
            step.effects.append(Effect(fp, "write", "recorded", "harness bashEditDiff"))


def _parse_claude(path: Path) -> Session | None:
    sess = Session(id=path.stem, path=str(path), harness="claude-code")
    pending: dict = {}
    seen_msg_ids: dict = {}
    n = 0
    turn = 0
    got_any = False
    for obj in _read_lines(path):
        ts = obj.get("timestamp")
        sid = obj.get("sessionId") or obj.get("session_id")
        if sid and sess.id == path.stem:
            sess.id = sid + (f"-{obj['agentId']}" if obj.get("agentId") else "")
        if obj.get("cwd") and not sess.cwd:
            sess.cwd = obj["cwd"]
        if obj.get("type") == "system" and obj.get("subtype") == "init" and obj.get("cwd"):
            sess.cwd = sess.cwd or obj["cwd"]
        if obj.get("isSidechain"):
            sess.subagent = True
        if ts:
            sess.started = sess.started or ts
            sess.ended = ts
        msg = obj.get("message")
        if obj.get("type") not in ("user", "assistant") or not isinstance(msg, dict):
            continue
        got_any = True
        role = msg.get("role") or obj["type"]
        content = msg.get("content")
        blocks = content if isinstance(content, list) else [{"type": "text", "text": content or ""}]
        if role == "assistant":
            mid = msg.get("id") or obj.get("uuid")
            if mid not in seen_msg_ids:
                turn += 1
                seen_msg_ids[mid] = turn
            this_turn = seen_msg_ids[mid]
        else:
            this_turn = turn
        stated_parts = []
        for b in blocks:
            if not isinstance(b, dict):
                continue
            bt = b.get("type")
            if bt == "text":
                text = b.get("text") or ""
                if not isinstance(text, str) or not text.strip() or looks_injected(text):
                    continue
                n += 1
                sess.steps.append(Step(n, ts, role, text=redact(text[:RESULT_KEEP], sess.redactions), turn=this_turn))
                if role == "assistant":
                    stated_parts.append(text)
            elif bt == "tool_use":
                name = str(b.get("name") or "unknown")
                args = b.get("input") if isinstance(b.get("input"), dict) else {}
                target, effects = tool_target_and_effects(name, args, obj.get("cwd") or sess.cwd)
                n += 1
                st = Step(n, ts, "tool", tool=name, call_id=b.get("id"),
                          target=redact(str(target)[:500], sess.redactions), args=args,
                          effects=effects, turn=this_turn, status="no-result")
                # the assistant's words in this same message, recorded at the time
                same = [s.text for s in sess.steps if s.role == "assistant" and s.turn == this_turn]
                st.stated = " ".join(same)[-600:]
                sess.steps.append(st)
                if st.call_id:
                    pending[st.call_id] = st
            elif bt == "tool_result":
                st = pending.pop(b.get("tool_use_id"), None)
                if st is None:
                    continue
                _finish_tool(st, block_text(b.get("content")), b.get("is_error"), sess.redactions)
                _harness_diff(st, obj.get("toolUseResult"))
    if not got_any:
        return None
    return sess


def _parse_codex(path: Path) -> Session | None:
    sess = Session(id=path.stem, path=str(path), harness="codex")
    pending: dict = {}
    n = 0
    turn = 0
    got_any = False
    for obj in _read_lines(path):
        ts = obj.get("timestamp")
        if ts:
            sess.started = sess.started or ts
            sess.ended = ts
        typ = obj.get("type")
        p = obj.get("payload") if isinstance(obj.get("payload"), dict) else obj
        if typ == "session_meta":
            sess.id = p.get("id") or sess.id
            sess.cwd = p.get("cwd") or sess.cwd
            continue
        if typ == "turn_context":
            sess.cwd = sess.cwd or p.get("cwd")
            continue
        if typ != "response_item":
            continue
        got_any = True
        pt = p.get("type")
        if pt == "message":
            role = p.get("role")
            if role not in ("user", "assistant"):
                continue
            text = "\n".join(c.get("text", "") for c in p.get("content") or [] if isinstance(c, dict))
            if not text.strip() or looks_injected(text) or text.lstrip().startswith(("<environment_context>", "<user_instructions>")):
                continue
            if role == "assistant":
                turn += 1
            n += 1
            sess.steps.append(Step(n, ts, role, text=redact(text[:RESULT_KEEP], sess.redactions), turn=turn))
        elif pt in ("function_call", "custom_tool_call", "local_shell_call"):
            name = p.get("name") or ("local_shell" if pt == "local_shell_call" else "unknown")
            raw = p.get("arguments") if pt == "function_call" else p.get("input")
            if pt == "local_shell_call":
                args = (p.get("action") or {})
            elif isinstance(raw, str):
                try:
                    args = json.loads(raw)
                    if not isinstance(args, dict):
                        args = {"input": raw}
                except (json.JSONDecodeError, ValueError):
                    args = {"input": raw}
            else:
                args = raw if isinstance(raw, dict) else {}
            target, effects = tool_target_and_effects(name, args, sess.cwd)
            turn += 1
            n += 1
            st = Step(n, ts, "tool", tool=name, call_id=p.get("call_id") or p.get("id"),
                      target=redact(str(target)[:500], sess.redactions), args=args,
                      effects=effects, turn=turn, status="no-result")
            prev = [s.text for s in sess.steps[-2:] if s.role == "assistant"]
            st.stated = " ".join(prev)[-600:]
            sess.steps.append(st)
            if st.call_id:
                pending[st.call_id] = st
        elif pt in ("function_call_output", "custom_tool_call_output", "local_shell_call_output"):
            st = pending.pop(p.get("call_id"), None)
            if st is None:
                continue
            out = p.get("output")
            text, code = "", None
            if isinstance(out, dict):
                text = str(out.get("content") or out.get("output") or "")
            elif isinstance(out, str):
                text = out
                try:
                    o = json.loads(out)
                    if isinstance(o, dict):
                        text = str(o.get("output", text))
                        code = (o.get("metadata") or {}).get("exit_code")
                except (json.JSONDecodeError, ValueError):
                    pass
            _finish_tool(st, text, None, sess.redactions)
            if isinstance(code, int):
                st.exit_code, st.exit_basis = code, "recorded"
                st.status = "ok" if code == 0 else "error"
                st.output_fail = st.output_fail and code == 0
    return sess if got_any else None


# Pi writes one {"type": "session"} header (id, cwd) then {"type": "message"}
# records whose message.content holds text / thinking / toolCall blocks, with
# results arriving as {"role": "toolResult", "toolCallId", "toolName",
# "isError", "content"} messages. Tool names are lowercase and differ from the
# names the effect rules know, so the adapter maps them onto canonical names;
# anything unmapped keeps its own name and gets a generic JSON target.
PI_TOOL_ALIASES = {
    "read": "Read",
    "edit": "Edit",
    "write": "Write",
    "bash": "Bash",
    "bg_task": "Bash",
    "subagent": "Agent",
    "skill": "Skill",
}

def _parse_pi(path: Path) -> Session | None:
    sess = Session(id=path.stem, path=str(path), harness="pi")
    pending: dict = {}
    n = 0
    turn = 0
    got_any = False
    for obj in _read_lines(path):
        if not isinstance(obj, dict):
            continue
        otype = obj.get("type")
        ts = obj.get("timestamp")
        if otype == "session":
            if obj.get("id"):
                sess.id = str(obj["id"])
            if obj.get("cwd"):
                sess.cwd = obj["cwd"]
            if ts:
                sess.started = sess.started or ts
            continue
        if otype != "message":
            continue
        msg = obj.get("message")
        if not isinstance(msg, dict):
            continue
        got_any = True
        role = msg.get("role")
        if ts:
            sess.started = sess.started or ts
            sess.ended = ts
        if role == "toolResult":
            st = pending.pop(msg.get("toolCallId"), None)
            if st is not None:
                result_text = block_text(msg.get("content"))
                if not result_text and msg.get("errorMessage"):
                    result_text = str(msg["errorMessage"])
                _finish_tool(st, result_text, msg.get("isError"), sess.redactions)
            continue
        if role not in ("user", "assistant"):
            continue
        if role == "assistant":
            turn += 1
        this_turn = turn
        content = msg.get("content")
        blocks = content if isinstance(content, list) else [{"type": "text", "text": content or ""}]
        stated_texts = []
        new_tools = []
        for b in blocks:
            if not isinstance(b, dict):
                continue
            bt = b.get("type")
            if bt == "text":
                text = b.get("text") or ""
                if not isinstance(text, str) or not text.strip() or looks_injected(text):
                    continue
                n += 1
                step = Step(n, ts, role, text=redact(text[:RESULT_KEEP], sess.redactions), turn=this_turn)
                sess.steps.append(step)
                if role == "assistant":
                    stated_texts.append(step.text)
            elif bt == "toolCall":
                raw_name = b.get("name") or "unknown"
                raw_args = b.get("arguments")
                if isinstance(raw_args, str):
                    try:
                        args = json.loads(raw_args)
                        args = args if isinstance(args, dict) else {"input": raw_args}
                    except (json.JSONDecodeError, ValueError):
                        args = {"input": raw_args}
                else:
                    args = raw_args if isinstance(raw_args, dict) else {}
                # bg_task only runs a command on action=start; status/kill/wait
                # calls carry an id, not a command, so they stay unmapped.
                name = PI_TOOL_ALIASES.get(raw_name, raw_name)
                if raw_name == "bg_task" and "command" not in args:
                    name = raw_name
                target, effects = tool_target_and_effects(name, args, sess.cwd)
                n += 1
                st = Step(n, ts, "tool", tool=name, call_id=b.get("id"),
                          target=redact(str(target)[:500], sess.redactions), args=args,
                          effects=effects, turn=this_turn, status="no-result")
                sess.steps.append(st)
                new_tools.append(st)
                if st.call_id:
                    pending[st.call_id] = st
        for st in new_tools:
            st.stated = " ".join(stated_texts)[-600:]
    return sess if got_any else None


