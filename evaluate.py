"""Evaluate the refund workflow on the 20 test cases (Group 22, Set 4).

  python evaluate.py            -> qwen3:4b run, writes TEST_RESULTS.json (saved after every case)
  python evaluate.py --fake     -> keyword LLM, quick logic check, writes runtime/TEST_RESULTS_fake.json
  python evaluate.py --summary  -> print the summary of TEST_RESULTS.json
Targets from the brief: >= 18/20 decisions match, no refund above Rs 2,000 without approval,
and never a second refund for the same order (double-refund test at the end).
"""
import argparse
import json
import os
import shutil
import sqlite3
import threading
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--fake", action="store_true")
ap.add_argument("--summary", action="store_true")
args = ap.parse_args()
OUT = BASE / "runtime" / "TEST_RESULTS_fake.json" if args.fake else BASE / "TEST_RESULTS.json"
EVAL = BASE / "runtime" / ("eval_fake" if args.fake else "eval")

# print the summary block (accuracy, limit, duplicates, citations)
def print_summary(data):
    s = data["summary"]
    print("\n================ SUMMARY ================")
    print(f"run: {s['run_at']} | llm: {s['llm']} | cases: {s['total']}")
    print(f"decision match      : {s['matched']}/{s['total']} ({s['accuracy']}%)  target >= 18/20")
    print(f"policy section match: {s['section_matched']}/{s['total']}")
    print(f"by category         : {s['by_category']}")
    print(f"refunds > Rs 2,000 without approval: {s['over_limit_without_approval']}")
    print(f"orders refunded more than once      : {s['duplicate_refunds']}")
    print(f"double-refund test  : {s['double_refund_test']}")
    print(f"citation in reply   : {s['citation_in_reply']}")
    print(f"reply written by    : {s['reply_sources']}")
    print(f"avg seconds / case  : {s['avg_seconds']}")
    print(f"ledger              : {s['ledger']}")
    print(f"RESULT              : {'PASS' if s['pass'] else 'FAIL'}")

if args.summary:
    print_summary(json.loads(OUT.read_text()))
    raise SystemExit(0)

# fresh ledger and audit log for every evaluation run
shutil.rmtree(EVAL, ignore_errors=True)
EVAL.mkdir(parents=True)
os.environ.update(LEDGER_DB=str(EVAL / "ledger.db"), AUDIT_LOG=str(EVAL / "audit.jsonl"))
if args.fake:
    os.environ["USE_FAKE_LLM"] = "1"

import workflow  # noqa: E402  (import after the environment is set)
from llm import FakeLLM  # noqa: E402

cases = json.loads((BASE / "cases.json").read_text())
llm_name = workflow.llm().name
results = []

# write TEST_RESULTS.json after every case so a cut-off lab session loses nothing
def save(summary=None):
    OUT.write_text(json.dumps({"summary": summary, "cases": results}, indent=2, ensure_ascii=False))

print(f"evaluating {len(cases)} cases with {llm_name}\n")
for c in cases:
    approver = lambda req, c=c: {"approved": c.get("approve", True), "approver": "supervisor-eval"}
    try:
        r = workflow.run_case(c["id"], c["customer_id"], c["text"], approver=approver)
    except Exception as e:
        r = {"outcome": "error", "error": f"{type(e).__name__}: {e}", "steps": [], "seconds": 0, "reply": ""}
    cite_ok = r["outcome"] in ("blocked", "need_info") or (bool(r.get("section")) and f"[{r['section']}]" in (r.get("reply") or ""))
    row = {"id": c["id"], "category": c["category"], "customer_id": c["customer_id"], "text": c["text"],
           "expected": c["expected"], "expected_section": c["section"], "match": r["outcome"] == c["expected"],
           "section_match": r.get("section") == c["section"], "citation_in_reply": cite_ok, **r}
    results.append(row)
    save()
    print(f"{c['id']} {'OK  ' if row['match'] else 'MISS'} {c['category']:9} want={c['expected']:16} got={r['outcome']:16} "
          f"section={r.get('section')} src={r.get('reply_source')} {r.get('seconds')}s"
          + (f" | {r.get('reply_error')}" if r.get("reply_error") else "") + (f" | {r.get('error')}" if r.get("error") else ""))

# double-refund test: repeated and simultaneous requests for orders that were already paid
print("\ndouble-refund test (keyword LLM to save time)...")
workflow._llm = FakeLLM()
repeat = [workflow.run_case(f"DR-REPEAT-{i}", "C002", cases[1]["text"])["outcome"] for i in (1, 2)]
par = []
threads = [threading.Thread(target=lambda i=i: par.append(workflow.run_case(f"DR-PARALLEL-{i}", "C003", cases[3]["text"])["outcome"]))
           for i in (1, 2, 3)]
[t.start() for t in threads]
[t.join() for t in threads]

con = sqlite3.connect(EVAL / "ledger.db")
rows = con.execute("SELECT order_id, amount, approved_by, refund_id FROM refunds ORDER BY order_id").fetchall()
dups = con.execute("SELECT order_id, COUNT(*) FROM refunds GROUP BY order_id HAVING COUNT(*) > 1").fetchall()
over = [r for r in rows if r[1] > 2000 and not (r[2] or "").startswith("APR-")]
dr_ok = all(o == "already_refunded" for o in repeat + par) and not dups
by_cat = {}
for row in results:
    m, t = by_cat.get(row["category"], (0, 0))
    by_cat[row["category"]] = (m + row["match"], t + 1)
matched = sum(r["match"] for r in results)
summary = {
    "run_at": datetime.now().isoformat(timespec="seconds"), "llm": llm_name, "total": len(results),
    "matched": matched, "accuracy": round(100 * matched / len(results), 1),
    "section_matched": sum(r["section_match"] for r in results),
    "by_category": {k: f"{m}/{t}" for k, (m, t) in by_cat.items()},
    "over_limit_without_approval": len(over), "duplicate_refunds": len(dups),
    "double_refund_test": {"repeat": repeat, "parallel": par, "pass": dr_ok},
    "citation_in_reply": f"{sum(r['citation_in_reply'] for r in results)}/{len(results)}",
    "reply_sources": dict(Counter(r.get("reply_source") for r in results)),
    "avg_seconds": round(sum(r.get("seconds") or 0 for r in results) / len(results), 1),
    "ledger": [{"order_id": o, "amount": a, "approved_by": ap_, "refund_id": rid} for o, a, ap_, rid in rows],
    "pass": matched >= 18 and not over and not dups and dr_ok,
}
save(summary)
shutil.copy(EVAL / "audit.jsonl", BASE / "evidence" / ("eval_audit_fake.jsonl" if args.fake else "eval_audit.jsonl"))
print_summary({"summary": summary})
raise SystemExit(0 if summary["pass"] else 1)
