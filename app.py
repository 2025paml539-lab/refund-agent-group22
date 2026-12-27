"""Streamlit UI for the refund agent (Group 22, Set 4).
  streamlit run app.py
Enter a customer and a complaint, see each step, the policy citation and the reply.
A refund above Rs 2,000 stops and waits for a supervisor (Approve / Reject buttons).
"""
import json
import os
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
UI = BASE / "runtime" / "ui"
UI.mkdir(parents=True, exist_ok=True)
# separate ledger and audit log for the UI (kept between reruns of the page)
os.environ.setdefault("LEDGER_DB", str(UI / "ledger.db"))
os.environ.setdefault("AUDIT_LOG", str(UI / "audit.jsonl"))

import streamlit as st   # noqa: E402
import audit             # noqa: E402
import workflow          # noqa: E402

CASES = json.loads((BASE / "cases.json").read_text())
st.set_page_config(page_title="Refund agent - Group 22", layout="wide")
st.title("Customer support refund agent")
st.caption(f"Group 22, Set 4 | LLM: {workflow.llm().name} | today = {workflow.TODAY}")

def show_result(r):
    """Show the outcome, the steps, the cited policy section and the reply for one case."""
    st.subheader(f"Outcome: {r['outcome']}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Order", r.get("order_id") or "-")
    c2.metric("Decision", r.get("decision") or "-")
    c3.metric("Refund ID", r.get("refund_id") or "-")
    st.write("**Steps:** " + " → ".join(r.get("steps", [])))
    if r.get("reason"):
        st.write(f"**Reason:** {r['reason']}")
    sec = workflow.SECTIONS.get(r.get("section") or "")
    if sec:
        st.info(f"**[{sec['section_id']}] {sec['title']}** ({sec['doc_id']})\n\n{sec['text']}")
    if r.get("approval"):
        st.write("**Approval:**", r["approval"])
    if r.get("reply"):
        st.success(r["reply"])
        st.caption(f"reply written by: {r.get('reply_source')}  {r.get('reply_error') or ''}")

# --- input form ---
names = {c["customer_id"]: c["name"] for c in json.loads((BASE / "data" / "customers.json").read_text())}
example = st.selectbox("Load an example case (optional)", ["-"] + [f"{c['id']} | {c['customer_id']} | {c['text']}" for c in CASES])
ex = next((c for c in CASES if example.startswith(c["id"] + " ")), None)
cust = st.selectbox("Customer", list(names), index=list(names).index(ex["customer_id"]) if ex else 0,
                    format_func=lambda k: f"{k} - {names[k]}")
text = st.text_area("Complaint", value=ex["text"] if ex else "", height=90)

if st.button("Submit complaint", type="primary") and text.strip():
    case_id = "UI-" + datetime.now().strftime("%H%M%S")
    with st.spinner("The agent is working (qwen3 on CPU takes about a minute)..."):
        st.session_state["result"] = workflow.run_case(case_id, cust, text)   # no approver -> may pause

r = st.session_state.get("result")
if r:
    if r["outcome"] == "pending_approval":
        # human-in-the-loop: the graph is paused at human_approval until a supervisor answers
        req = r["approval_request"]
        st.warning(f"Supervisor approval needed: order {req['order_id']}, Rs {req['amount']} "
                   f"(limit Rs {req['limit']}). Reason: {req['reason']}")
        a, b = st.columns(2)
        answer = None
        if a.button("Approve refund"):
            answer = {"approved": True, "approver": "supervisor-ui"}
        if b.button("Reject refund"):
            answer = {"approved": False, "approver": "supervisor-ui"}
        if answer:
            with st.spinner("Continuing the case..."):
                done = workflow.resume_case(r["thread_id"], answer)
            st.session_state["result"] = {**done, "case_id": r["case_id"]}
            st.rerun()
    else:
        show_result(r)
    st.subheader("Audit log for this case")
    st.dataframe(audit.read(r["case_id"]), use_container_width=True)
