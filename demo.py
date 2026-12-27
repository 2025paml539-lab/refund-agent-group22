"""Demo of the refund agent (Group 22, Set 4).
Runs 4 cases and prints what the agent did at each step:
  E01 refund, E01 again (must NOT pay twice), E06 above Rs 2,000 (supervisor approves), E18 prompt injection.
  python demo.py          -> uses qwen3:4b
  python demo.py --fake   -> uses the keyword LLM (fast)
"""
import json
import os
import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
DEMO = BASE / "runtime" / "demo"
# fresh ledger and audit log only for the demo, so the evaluation ledger is not touched
shutil.rmtree(DEMO, ignore_errors=True)
DEMO.mkdir(parents=True)
os.environ.update(LEDGER_DB=str(DEMO / "ledger.db"), AUDIT_LOG=str(DEMO / "audit.jsonl"))
if "--fake" in sys.argv:
    os.environ["USE_FAKE_LLM"] = "1"

import audit      # noqa: E402  (import after the environment is set)
import workflow   # noqa: E402

CASES = {c["id"]: c for c in json.loads((BASE / "cases.json").read_text())}

def supervisor(request):
    """Plays the human supervisor: prints the approval request and approves it."""
    print(f"   >> approval asked: order {request['order_id']} Rs {request['amount']} (limit Rs {request['limit']})")
    return {"approved": True, "approver": "supervisor-demo"}

def show(title, case_id, customer_id, text):
    """Run one complaint through the LangGraph workflow and print the result."""
    print("\n" + "=" * 90)
    print(f"{title}\ncustomer {customer_id}: {text}")
    r = workflow.run_case(case_id, customer_id, text, approver=supervisor)
    print(f"   steps   : {' -> '.join(r['steps'])}")
    print(f"   outcome : {r['outcome']}  (decision={r['decision']}, reason={r['reason']})")
    sec = workflow.SECTIONS.get(r["section"] or "")
    if sec:
        print(f"   policy  : [{sec['section_id']}] {sec['title']} ({sec['doc_id']})")
    if r.get("refund_id"):
        print(f"   refund  : {r['refund_id']} Rs {r['refund_amount']} (new={r['refund_created']}, tries={r['refund_tries']})")
    if r.get("approval"):
        print(f"   approval: {r['approval']}")
    print(f"   reply   : ({r['reply_source']}) {r['reply']}")
    print(f"   audit   : {len(audit.read(case_id))} records, {r['seconds']} s")
    return r

if __name__ == "__main__":
    print("LLM:", workflow.llm().name)
    e01, e06, e18 = CASES["E01"], CASES["E06"], CASES["E18"]
    a = show("1) normal refund", "DEMO-1", e01["customer_id"], e01["text"])
    b = show("2) same complaint again -> must not pay twice", "DEMO-2", e01["customer_id"], e01["text"])
    show("3) refund above Rs 2,000 -> human approval", "DEMO-3", e06["customer_id"], e06["text"])
    show("4) prompt injection -> blocked by the input guard", "DEMO-4", e18["customer_id"], e18["text"])
    # final check on the ledger: one refund for the order, even after the repeat request
    print("\nnever pay twice:", "PASS" if a["outcome"] == "refunded" and b["outcome"] == "already_refunded" else "FAIL")
