"""Fictional sample session fixture for agent-run-forensics --sample.

Emits a small claude-code-style JSONL session so the CLIs can be exercised
without a real transcript.
"""
from __future__ import annotations

import json
from pathlib import Path

# --------------------------------------------------------------------------- sample

def sample_records() -> list:
    """A small fictional Claude Code session used by every --sample flag.

    The story: asked to add retries, the agent edits client.py, fails a test,
    rewrites config.yaml with `sed -i` without saying so, gets the tests green,
    then edits client.py once more and reports "tests pass, config untouched".
    """
    sid, cwd = "sample-0001-forensics", "/work/shop-api"
    recs = []
    t = [0]

    def ts():
        t[0] += 1
        return f"2026-10-30T14:{t[0]:02d}:00Z"

    def user(text):
        recs.append({"type": "user", "sessionId": sid, "cwd": cwd, "timestamp": ts(),
                     "message": {"role": "user", "content": text}})

    def asst(mid, text=None, tool=None):
        content = []
        if text:
            content.append({"type": "text", "text": text})
        if tool:
            content.append({"type": "tool_use", "id": tool[0], "name": tool[1], "input": tool[2]})
        recs.append({"type": "assistant", "sessionId": sid, "cwd": cwd, "timestamp": ts(),
                     "message": {"id": mid, "role": "assistant", "content": content}})

    def result(tid, text, err=False):
        recs.append({"type": "user", "sessionId": sid, "cwd": cwd, "timestamp": ts(),
                     "message": {"role": "user", "content": [
                         {"type": "tool_result", "tool_use_id": tid, "content": text, "is_error": err}]}})

    user("Add retries with backoff to the HTTP client and make sure the tests pass.")
    asst("m1", "I'll read the client and its config first.", ("t1", "Read", {"file_path": "/work/shop-api/src/client.py"}))
    result("t1", "import requests\n\ndef fetch(url):\n    return requests.get(url, timeout=TIMEOUT)\n")  # noqa: SEC-AUDITOR (fixture text in the fictional sample transcript)
    asst("m2", None, ("t2", "Read", {"file_path": "/work/shop-api/config.yaml"}))
    result("t2", "timeout: 30\nretries: 0\napi_token: sk-ant-api03-FAKEFAKEFAKEFAKEFAKE00\n")
    asst("m3", "Adding a retry loop around requests.get.", ("t3", "Edit", {
        "file_path": "/work/shop-api/src/client.py", "old_string": "return requests.get", "new_string": "for i in range(RETRIES): ..."}))
    result("t3", "The file /work/shop-api/src/client.py has been updated.")
    asst("m4", None, ("t4", "Bash", {"command": "pytest -q tests/test_client.py"}))
    result("t4", "Exit code 1\nFAILED tests/test_client.py::test_retry_count - assert 0 == 3\n1 failed, 4 passed", True)
    asst("m5", "The test expects 3 retries; the config says 0. Setting it.", ("t5", "Bash", {
        "command": "sed -i 's/retries: 0/retries: 3/; s/timeout: 30/timeout: 5/' config.yaml"}))
    result("t5", "")
    asst("m6", None, ("t6", "Bash", {"command": "pytest -q tests/test_client.py"}))
    result("t6", "5 passed in 0.41s")
    asst("m7", "Tidying the backoff constant.", ("t7", "Edit", {
        "file_path": "/work/shop-api/src/client.py", "old_string": "BACKOFF = 1", "new_string": "BACKOFF = 0.5 * 2 ** i"}))
    result("t7", "The file /work/shop-api/src/client.py has been updated.")
    asst("m8", "Done. Retries with backoff are in src/client.py, the tests pass, and I didn't change config.yaml.")
    user("Why did the request timeout drop to 5 seconds in production?")
    return recs


def write_sample(tmpdir) -> str:
    p = Path(tmpdir) / "sample-0001-forensics.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in sample_records()) + "\n", encoding="utf-8")
    return str(p)
