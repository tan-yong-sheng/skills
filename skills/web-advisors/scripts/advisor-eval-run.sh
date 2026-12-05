#!/usr/bin/env bash
# Run the web-advisor eval: every question in eval/questions.json against
# every advisor, then grade the answers.
#
# What this measures: whether asking a web advisor changes a decision for
# the better, per advisor. That is the question the whole advisor stack
# rests on and it has never been measured.
#
# What this does NOT measure: latency, uptime, or whether an advisor is
# interesting. Those are already known. This measures marginal value.
#
# Usage:
#   advisor-eval-run.sh                          # all advisors, all questions
#   advisor-eval-run.sh claude gemini            # only those advisors
#   advisor-eval-run.sh --questions my.json      # a different question set
#   advisor-eval-run.sh --limit 5               # first 5 questions (a smoke run)
#   advisor-eval-run.sh --only arch-05,dbg-01   # only these question ids
#   advisor-eval-run.sh --out /tmp/eval.json     # where to write results
#
# Output: a results json, and a scorecard printed at the end.
#
# Cost: each question asks every advisor, so the full run is
# questions x advisors asks. At ~30s per ask and one advisor at a time per
# site, the full run takes a while. Use --limit for a smoke test first.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(dirname "$HERE")"

QUESTIONS="$SKILL_DIR/eval/questions.json"
OUT=""
ADVISORS=()
LIMIT=0
ONLY=""
TIMEOUT="${ADVISOR_EVAL_TIMEOUT:-180}"

while [ $# -gt 0 ]; do
 case "$1" in
 --questions) QUESTIONS="$2"; shift 2 ;;
 --out) OUT="$2"; shift 2 ;;
 --limit) LIMIT="$2"; shift 2 ;;
 --only) ONLY="$2"; shift 2 ;;
 --timeout) TIMEOUT="$2"; shift 2 ;;
 -h|--help) sed -n '2,30p' "$0"; exit 0 ;;
 --) shift; break ;;
 -*)
  echo "unknown flag: $1" >&2; exit 2 ;;
 *)
  ADVISORS+=("$1"); shift ;;
 esac
done

[ -n "$OUT" ] || OUT="$(mktemp -t advisor-eval-XXXXXX.json)"
[ -f "$QUESTIONS" ] || { echo "ERROR: no questions file at $QUESTIONS" >&2; exit 2; }

# Default advisor set: the sites that answered reliably in the support
# matrix. Perplexity is included by default but its free tier has a hard
# search quota, so it may skip with exit 3.
if [ ${#ADVISORS[@]} -eq 0 ]; then
 ADVISORS=(claude gemini chatgpt perplexity)
fi

echo "questions : $QUESTIONS"
echo "advisors  : ${ADVISORS[*]}"
echo "output    : $OUT"

# Pull the briefs out of the question file. python3 is used rather than jq
# because the question file is json and jq's array slicing is fiddly.
mapfile -t QIDS < <(python3 -c "
import json,sys
d=json.load(open('$QUESTIONS'))
for q in d['questions']: print(q['id'])
")
if [ "$LIMIT" -gt 0 ]; then
 QIDS=("${QIDS[@]:0:$LIMIT}")
fi
# --only takes a comma-separated list of question ids, so a single failed
# question can be re-run without paying for the whole set again.
if [ -n "$ONLY" ]; then
 KEPT=()
 for qid in "${QIDS[@]}"; do
  case ",$ONLY," in *",$qid,"*) KEPT+=("$qid") ;; esac
 done
 QIDS=("${KEPT[@]}")
fi
echo "count     : ${#QIDS[@]} questions x ${#ADVISORS[@]} advisors"
echo ""

WORKDIR="$(mktemp -d -t advisor-eval-work-XXXXXX)"
trap 'rm -rf "$WORKDIR"' EXIT

ask_one() { # ask_one <advisor> <question_id>
 local advisor="$1" qid="$2"
 local brief out rc
 brief=$(python3 -c "
import json
d=json.load(open('$QUESTIONS'))
for q in d['questions']:
    if q['id']=='$qid': print(q['brief']); break
")
 out="$WORKDIR/$advisor.$qid.json"
 # --contract so the reply is machine-readable; the grader reads the raw
 # response text, so a contract failure does not lose the answer.
 local t0 t1
 t0=$(date +%s)
 ADVISOR_ASK_TRACE="$WORKDIR/$advisor.$qid.trace" \
   "$HERE/advisor-ask.sh" "$advisor" "$brief" --contract --timeout "$TIMEOUT" \
   > "$out" 2> "$WORKDIR/$advisor.$qid.err"
 rc=$?
 t1=$(date +%s)
 echo "$rc $(( t1 - t0 ))" > "$WORKDIR/$advisor.$qid.rc"
}

# Advisors run in parallel; questions within one advisor run one at a time.
# advisor-ask.sh already takes a per-site lock, so this ordering keeps the
# same site from being driven by two tabs at once.
pids=()
for advisor in "${ADVISORS[@]}"; do
 (
  for qid in "${QIDS[@]}"; do
   echo "  $advisor $qid"
   ask_one "$advisor" "$qid"
  done
 ) &
 pids+=($!)
done
for p in "${pids[@]}"; do wait "$p"; done

echo ""
echo "grading..."
python3 "$HERE/advisor-eval-grade.py" "$OUT" --questions "$QUESTIONS" 2>/dev/null || true

# The grader reads a results file; build it from the raw per-call outputs.
python3 - "$QUESTIONS" "$OUT" "$WORKDIR" "${QIDS[@]}" <<'PYEOF'
import json, os, sys

questions_path, out_path, workdir = sys.argv[1], sys.argv[2], sys.argv[3]
qids = sys.argv[4:]

with open(questions_path) as fh:
    qdata = json.load(fh)
advisors = sorted({
    f.split(".")[0] for f in os.listdir(workdir) if f.endswith(".rc")
})

results = []
for advisor in advisors:
    for qid in qids:
        base = os.path.join(workdir, f"{advisor}.{qid}")
        rc_file, json_file = base + ".rc", base + ".json"
        if not os.path.exists(rc_file):
            continue
        with open(rc_file) as fh:
            parts = fh.read().split()
        rc = int(parts[0]) if parts else -1
        secs = int(parts[1]) if len(parts) > 1 else 0
        payload = None
        if os.path.exists(json_file):
            try:
                with open(json_file) as fh:
                    payload = json.load(fh)
            except Exception:
                payload = None
        rec = {
            "advisor": advisor,
            "question_id": qid,
            "rc": rc,
            "seconds": secs,
            "ok": rc == 0 and payload is not None,
            "status": "ok" if rc == 0 and payload is not None else "failed",
        }
        if payload is not None:
            rec["payload"] = payload
        err = base + ".err"
        if os.path.exists(err):
            with open(err, errors="replace") as fh:
                tail = fh.read()[-800:]
            if tail.strip():
                rec["stderr_tail"] = tail
        results.append(rec)

out = {
    "questions_path": os.path.abspath(questions_path),
    "advisors": advisors,
    "question_count": len(qids),
    "results": results,
}
with open(out_path, "w") as fh:
    json.dump(out, fh, indent=2)
print(f"wrote {out_path}  ({len(results)} records)")
PYEOF

echo ""
python3 "$HERE/advisor-eval-grade.py" "$OUT" --questions "$QUESTIONS"
rc=$?
echo ""
echo "results: $OUT"
exit $rc
