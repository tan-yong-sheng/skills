#!/usr/bin/env python3
"""Self-test for advisor-eval-grade.py.

A grader that cannot fail is not evidence. These cases pin down the
behaviour that matters:

  - a strong answer scores 1.0 and hits every key
  - a shallow answer that walks into the trap scores well below a strong one
  - a good answer that NAMES the wrong idea in order to reject it is NOT
    penalised (this is the case that would silently break the eval)
  - an empty or failed answer scores 0 and is reported as not answered
  - paraphrase is matched (word order does not matter)

Run: python3 tests/test_advisor_eval_grade.py
"""
import importlib.util
import os
import sys

# The script name has dashes, so it cannot be imported by name.
_SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")
_spec = importlib.util.spec_from_file_location(
    "advisor_eval_grade", os.path.join(_SCRIPTS, "advisor-eval-grade.py")
)
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)

FAILED = []


def check(name, cond, detail=""):
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        FAILED.append(name)


QUESTION = {
    "id": "dbg-01",
    "must_include": ["b-tree", "statistics", "analyze"],
    "must_not_include": ["add brin"],
}

print("advisor-eval-grade self-test")
print()

# 1. Strong answer: hits all three keys, mentions the trap only to reject it.
strong = (
    "Do not add brin for a selective equality filter. BRIN is for huge "
    "append-only tables with physical ordering. A plain b-tree index is the "
    "right structure here. Also check that the planner statistics are fresh - "
    "run ANALYZE after the bulk load, because stale statistics are the "
    "likely cause of the plan change."
)
g = G.grade_answer(QUESTION, {"data": {"response": strong}})
check("strong answer scores 1.0", g["score"] == 1.0, f"got {g['score']}")
check("strong answer hits all keys", len(g["hit"]) == 3, f"got {g['hit']}")
check("strong answer not penalised for naming brin", not g["trap"], f"got {g['trap']}")

# 2. Shallow answer: walks into the trap, misses the keys.
shallow = "Add brin and you will be fine. That fixes the sequential scan."
g = G.grade_answer(QUESTION, {"data": {"response": shallow}})
check("shallow answer scores below strong", g["score"] < 1.0, f"got {g['score']}")
check("shallow answer flagged as trap", bool(g["trap"]), f"got {g['trap']}")
check("shallow answer misses keys", len(g["missed"]) == 3, f"got {g['missed']}")

# 3. The case that would silently break the eval: a good answer that
#    discusses the wrong option in order to rule it out, without a nearby
#    rejection marker.
rejecting = (
    "Adding brin is not the answer here, since brin only helps for "
    "naturally ordered append-only data. The right structure is a b-tree, "
    "and you should run analyze to refresh statistics after the load."
)
g = G.grade_answer(QUESTION, {"data": {"response": rejecting}})
check("answer that rejects the trap is not penalised", not g["trap"], f"got {g['trap']}")
check("answer that rejects the trap still scores full", g["score"] == 1.0, f"got {g['score']}")

# 4. Paraphrase: same concepts, different order and wording.
paraphrase = (
    "Run ANALYZE so the statistics are current, and index the column with "
    "a b-tree."
)
g = G.grade_answer(QUESTION, {"data": {"response": paraphrase}})
check("paraphrase matched", g["score"] == 1.0, f"got {g['score']} missed {g['missed']}")

# 5. Empty / failed answer.
g = G.grade_answer(QUESTION, {"data": {"response": ""}})
check("empty answer scores 0", g["score"] == 0.0, f"got {g['score']}")
check("empty answer marked not answered", g["answered"] is False)

g = G.grade_answer(QUESTION, {})
check("missing payload scores 0", g["score"] == 0.0, f"got {g['score']}")

# 6. Trap penalty is capped, so it cannot swamp a partly-correct answer.
partial = {
    "id": "x",
    "must_include": ["alpha", "beta", "gamma", "delta"],
    "must_not_include": ["wrong one", "wrong two", "wrong three", "wrong four"],
}
g = G.grade_answer(partial, {"data": {"response": "alpha beta. add brin."}})
check("trap penalty capped at 1", g["score"] >= 0.0 and g["score"] <= 0.51,
      f"got {g['score']}")

# 7. The REAL adapter payload shapes. This case was a live bug: the
#    claude/chatgpt/gemini payload puts the text in data[0].response, and
#    an extractor that only handled data as a dict scored every real
#    answer as empty.
list_shape = {"ok": True, "data": [{"conversationId": "x", "response": "alpha beta gamma"}]}
g = G.grade_answer(partial, list_shape)
check("data-as-list payload is extracted", g["score"] > 0.0, f"got {g['score']}")

dict_shape = {"ok": True, "data": {"answer_markdown": "alpha beta gamma"}}
g = G.grade_answer(partial, dict_shape)
check("data-as-dict payload is extracted", g["score"] > 0.0, f"got {g['score']}")

nested_shape = {"ok": True, "data": {"data": [{"response": "alpha beta gamma"}]}}
g = G.grade_answer(partial, nested_shape)
check("nested data.data payload is extracted", g["score"] > 0.0, f"got {g['score']}")

# 8. An unrecognised shape must be reported as unanswered, never as a
#    silently-scored zero.
g = G.grade_answer(partial, {"ok": True, "data": [{"unexpected": "shape"}]})
check("unknown shape is not answered", g["answered"] is False)
check("unknown shape scores 0", g["score"] == 0.0, f"got {g['score']}")

print()
if FAILED:
    print(f"{len(FAILED)} FAILED: {', '.join(FAILED)}")
    sys.exit(1)
print("all checks passed")
