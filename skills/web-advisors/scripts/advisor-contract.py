#!/usr/bin/env python3
"""Structured answer contract for advisor asks.

Builds a prompt that asks an advisor for a machine-parseable answer, and
parses an answer back into fields.

Why: an agent that reads prose has to guess what the advisor concluded, how
sure it is, and which statements are checkable. A fixed shape makes the answer
comparable across advisors, cacheable, and verifiable: every claim the advisor
makes is stated in a form the agent can go check.

Usage:
  advisor-contract.py build "<question>"          -> the wrapped prompt
  advisor-contract.py parse "<answer>"            -> structured JSON on stdout
  advisor-contract.py parse-file <file>            -> same, reading a file
"""

import json
import re
import sys

# The contract asks for sentinel-delimited blocks so parsing survives a
# verbose answer: the advisor can write a long explanation between the
# markers without corrupting the fields.
TEMPLATE = """{question}

Answer in this exact format, and nothing else around it.

BEGIN VERDICT
One line: your conclusion, stated as a decision or an action.
END VERDICT

BEGIN CONFIDENCE
One word: high, medium, or low.
END CONFIDENCE

BEGIN ASSUMPTIONS
One assumption per line, each starting with "- ". If you assumed nothing,
write "- none".
END ASSUMPTIONS

BEGIN CLAIMS
One checkable statement per line, each starting with "- ". Each must be
something that can be verified or falsified by running code, reading a file,
or looking up a fact. Do not put opinions or advice here.
END CLAIMS

BEGIN UNKNOWNS
One line per thing you could not determine or verify, each starting with
"- ". Write "- none" if there are none.
END UNKNOWNS

BEGIN ACTION
The single next step you would take, in one line.
END ACTION
"""


def build(question: str) -> str:
    return TEMPLATE.format(question=question)


# Each field is optional in practice: advisors skip markers or reword them.
# The parser is lenient on purpose - a partly-parsed answer is still useful,
# whereas a hard failure loses the whole response.
BLOCKS = {
    "verdict": "VERDICT",
    "confidence": "CONFIDENCE",
    "assumptions": "ASSUMPTIONS",
    "claims": "CLAIMS",
    "unknowns": "UNKNOWNS",
    "action": "ACTION",
}

LIST_FIELDS = {"assumptions", "claims", "unknowns"}


def _block(text: str, name: str):
    """Return the body of a BEGIN <name> ... END <name> block, or None."""
    # Tolerate leading markers like "**VERDICT**" and trailing punctuation.
    pattern = (
        r"BEGIN\s+\*?\*?" + name + r"\**\s*:?\s*\**\n?"
        r"(.*?)"
        r"END\s+\*?\*?" + name + r"\**"
    )
    m = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
    if not m:
        return None
    return m.group(1).strip()


def _bullets(body: str):
    out = []
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        line = re.sub(r"^[-*\u2022]\s*", "", line)
        if not line:
            continue
        out.append(line)
    return out


def parse(text: str) -> dict:
    result = {"ok": False, "fields": {}, "missing": [], "raw": text}
    fields = {}
    for key, marker in BLOCKS.items():
        body = _block(text, marker)
        if body is None:
            result["missing"].append(key)
            continue
        if key in LIST_FIELDS:
            items = _bullets(body)
            # "- none" means the empty list, not an item called "none".
            if len(items) == 1 and items[0].lower().rstrip(".") in (
                "none",
                "n/a",
                "no unknowns",
                "no claims",
                "no assumptions",
            ):
                items = []
            fields[key] = items
        else:
            fields[key] = body.strip()
    result["fields"] = fields
    result["ok"] = "verdict" in fields
    if "confidence" in fields:
        conf = fields["confidence"].strip().lower()
        for level in ("high", "medium", "low"):
            if level in conf:
                fields["confidence"] = level
                break
    return result


def main(argv):
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    cmd = argv[1]
    if cmd == "build":
        question = argv[2] if len(argv) > 2 else ""
        sys.stdout.write(build(question))
        return 0
    if cmd in ("parse", "parse-file"):
        if cmd == "parse-file":
            if len(argv) < 3:
                print("parse-file needs a path", file=sys.stderr)
                return 2
            with open(argv[2], "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        else:
            text = argv[2] if len(argv) > 2 else ""
        print(json.dumps(parse(text), indent=2, ensure_ascii=False))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
