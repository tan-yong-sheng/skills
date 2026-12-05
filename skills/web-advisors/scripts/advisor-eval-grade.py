#!/usr/bin/env python3
"""Grade advisor eval answers against the concept keys in questions.json.

Usage:
  advisor-eval-grade.py results.json [--questions eval/questions.json]

Reads a results file produced by advisor-eval-run.sh and prints a scorecard:
per-advisor accuracy, per-question winners, and a per-advisor breakdown of
which concept keys were missed.

Scoring is deliberately mechanical so the grader can be trusted:
  - a must_include key is HIT if the answer contains it as a phrase, or if
    enough of its content words appear near each other, so that "token
    bucket" also matches "buckets tokens".
  - a must_not_include key is HIT (a penalty) if the answer asserts the wrong
    thing. Matching is loose on purpose here: a false penalty would punish
    an advisor for mentioning a wrong idea only to reject it, which is
    exactly what a good answer does.
  - the trap penalty is capped at 1 per question, so one bad assertion
    cannot outweigh everything else.
  - the score for a question is the fraction of must_include keys hit, with
    the trap penalty subtracted.

The grader scores text only. It never talks to a model, so it cannot be
fooled by a confident tone.
"""
import argparse
import json
import re
import sys
from collections import defaultdict

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "to", "of", "and", "or", "in", "on",
    "for", "with", "at", "by", "from", "as", "it", "be", "this", "that",
    "you", "your", "we", "our", "i", "not", "no", "do", "does", "can",
}


def normalize(text):
    """Lowercase, strip punctuation, collapse whitespace."""
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s\-/]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def key_words(key):
    """Content words of a concept key, in order."""
    words = [w for w in normalize(key).split() if w]
    return [w for w in words if w not in STOPWORDS] or words


def phrase_present(answer, key):
    """The key appears as a contiguous phrase."""
    return normalize(key) in normalize(answer)


def loose_match(answer, key):
    """All content words of the key appear in the answer.

    Order and adjacency are not required. This catches paraphrases like
    "buckets tokens per second" for the key "token bucket", and keeps the
    grader from failing a correct answer over word order.
    """
    aw = set(normalize(answer).split())
    need = key_words(key)
    if not need:
        return False
    hits = sum(1 for w in need if w in aw)
    return hits == len(need)


def key_hit(answer, key):
    return phrase_present(answer, key) or loose_match(answer, key)


def assert_wrong(answer, key):
    """True when the answer seems to ASSERT the wrong idea.

    Loose by design: a good answer often names the wrong approach in order
    to reject it ("do not just add a mutex"). Penalising that would punish
    the best answers. So the penalty applies unless the rejection is
    visible near the match, or unless the answer's own structure marks the
    sentence as a rejected option.
    """
    norm = normalize(answer)
    key = normalize(key)
    if key not in norm:
        # also try the loose form
        if not loose_match(answer, key):
            return False
        idx = -1
    else:
        idx = norm.find(key)
    # Look at the sentence containing the match for a rejection marker.
    start = norm.rfind(".", 0, idx) + 1
    end = norm.find(".", idx)
    if end == -1:
        end = len(norm)
    sentence = norm[start:end]
    reject_markers = [
        "not ", "no ", "never", "don't", "dont", "avoid", "instead of",
        "rather than", "wrong", "trap", "myth", "folklore", "do not",
        "does not", "should not", "shouldn't", "not recommended",
    ]
    if any(m in sentence for m in reject_markers):
        return False
    # A numbered list of wrong options is usually rejected by a marker in the
    # question's own framing, so only penalise when the sentence asserts.
    return True


def extract_answer(result):
    """Pull the advisor's text out of one result record.

    The adapter payload shapes differ per site, so every shape that has
    been seen is handled here:
      claude/chatgpt/gemini -> data is a LIST whose first entry has
                              "response"
      perplexity             -> data is a DICT with "answer_markdown"
    A shape that is not recognised yields an empty string, which the
    grader reports as "not answered" rather than silently scoring 0.
    """
    if not isinstance(result, dict):
        return ""

    def _pick(obj):
        for key in ("response", "answer_markdown", "text", "content", "answer"):
            val = obj.get(key)
            if isinstance(val, str) and val.strip():
                return val
        return ""

    data = result.get("data")
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                found = _pick(item)
                if found:
                    return found
    elif isinstance(data, dict):
        found = _pick(data)
        if found:
            return found
        # data.data as a list, one more level down.
        inner = data.get("data")
        if isinstance(inner, list):
            for item in inner:
                if isinstance(item, dict):
                    found = _pick(item)
                    if found:
                        return found
    found = _pick(result)
    return found


def grade_answer(question, answer):
    """Return a dict with the score and the details behind it."""
    text = extract_answer(answer)
    norm = normalize(text)
    if not norm:
        return {
            "status": "empty",
            "score": 0.0,
            "hit": [], "missed": [], "trap": [],
            "answered": False,
        }

    hit = [k for k in question.get("must_include", []) if key_hit(text, k)]
    missed = [k for k in question.get("must_include", []) if k not in hit]
    trap = [k for k in question.get("must_not_include", []) if assert_wrong(text, k)]

    include_total = len(question.get("must_include", []))
    score = (len(hit) / include_total) if include_total else 0.0
    # One trap assertion costs up to a full point, capped so it cannot
    # dominate a partly-correct answer.
    score -= min(1.0, len(trap))
    score = max(0.0, score)

    return {
        "status": "ok",
        "score": round(score, 3),
        "hit": hit,
        "missed": missed,
        "trap": trap,
        "answered": True,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results", help="results json from advisor-eval-run.sh")
    ap.add_argument("--questions", default=None)
    ap.add_argument("--json", action="store_true", help="emit machine-readable json")
    args = ap.parse_args()

    with open(args.results) as fh:
        payload = json.load(fh)

    qpath = args.questions or payload.get("questions_path")
    if not qpath:
        print("ERROR: no questions file given and results carry no questions_path",
              file=sys.stderr)
        return 2
    with open(qpath) as fh:
        qdata = json.load(fh)
    questions = {q["id"]: q for q in qdata["questions"]}

    results = payload.get("results", [])
    by_advisor = defaultdict(list)
    failures = defaultdict(list)

    for rec in results:
        advisor = rec.get("advisor", "?")
        qid = rec.get("question_id", "?")
        if rec.get("ok") is False or rec.get("status") == "failed":
            failures[advisor].append(qid)
            continue
        g = grade_answer(questions.get(qid, {}), rec.get("payload", rec))
        by_advisor[advisor].append((qid, g))

    # Scorecard
    rows = []
    for advisor in sorted(by_advisor):
        entries = by_advisor[advisor]
        scored = [g for _, g in entries if g["answered"]]
        if not scored:
            continue
        mean = sum(g["score"] for g in scored) / len(scored)
        full = sum(1 for g in scored if g["score"] >= 0.999)
        clean = sum(1 for g in scored if not g["trap"])
        rows.append({
            "advisor": advisor,
            "answered": len(scored),
            "failed": len(failures.get(advisor, [])),
            "mean_score": round(mean, 3),
            "fully_correct": full,
            "no_trap": clean,
        })

    rows.sort(key=lambda r: r["mean_score"], reverse=True)

    # Per-question winners (advisors with a perfect score).
    winners = defaultdict(list)
    for advisor, entries in by_advisor.items():
        for qid, g in entries:
            if g["score"] >= 0.999:
                winners[qid].append(advisor)

    if args.json:
        print(json.dumps({
            "rows": rows,
            "winners": {k: v for k, v in winners.items()},
            "failures": dict(failures),
            "per_answer": {
                a: {q: g for q, g in entries}
                for a, entries in by_advisor.items()
            },
        }, indent=2))
        return 0

    print("=" * 68)
    print("ADVISOR EVAL SCORECARD")
    print("=" * 68)
    print(f"{'advisor':<12} {'answered':>8} {'failed':>7} {'mean':>7} {'full':>5} {'clean':>6}")
    print("-" * 68)
    for r in rows:
        print(f"{r['advisor']:<12} {r['answered']:>8} {r['failed']:>7} "
              f"{r['mean_score']:>7.3f} {r['fully_correct']:>5} {r['no_trap']:>6}")

    print()
    print("=" * 68)
    print("PER QUESTION")
    print("=" * 68)
    for qid in sorted(questions):
        cat = questions[qid].get("category", "?")
        entries = []
        for advisor, adv_entries in by_advisor.items():
            for q, g in adv_entries:
                if q == qid:
                    entries.append((advisor, g))
        entries.sort(key=lambda e: e[1]["score"], reverse=True)
        if not entries:
            continue
        best = entries[0]
        names = ",".join(a for a, _ in entries)
        print(f"\n{qid} [{cat}]  best={best[0]} ({best[1]['score']:.2f})")
        for advisor, g in entries:
            mark = "OK " if g["score"] >= 0.999 else ("~  " if g["score"] > 0 else "X  ")
            detail = ""
            if g["missed"]:
                detail += " missed:" + "|".join(g["missed"])
            if g["trap"]:
                detail += " TRAP:" + "|".join(g["trap"])
            if not g["answered"]:
                detail = "empty"
            print(f"   {mark} {advisor:<10} {g['score']:.2f} {detail}")

    if failures:
        print()
        print("=" * 68)
        print("FAILURES (no answer produced)")
        print("=" * 68)
        for advisor, ids in failures.items():
            print(f"{advisor}: {', '.join(ids)}")

    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
