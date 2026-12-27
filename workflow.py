"""Refund resolution workflow (Group 22, Set 4) built with LangGraph.

input_check -> understand_llm -> mcp_order -> a2a_logistics -> rag_retrieve -> decide_rule
  -> [human_approval if above Rs 2,000] -> pay_refund (max 3 tries, same idempotency key)
  -> write_reply (LLM + output guard) -> END
The refund decision is made by plain code from the retrieved policy, not by the LLM.
"""
import json
import os
import time
import uuid
from datetime import date
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

import audit
import guardrails as g
import rag
import tools
from llm import FakeLLM, get_llm

BASE = Path(__file__).resolve().parent
TODAY = os.getenv("TODAY", "2026-12-27")      # fixed "today" so results are repeatable
MAX_REFUND_TRIES = 3
CUSTOMERS = {c["customer_id"]: c for c in json.loads((BASE / "data" / "customers.json").read_text())}
SECTIONS = {c["section_id"]: c for c in rag.KB}
OUTCOME_TEXT = {
    "refunded": "refund approved and paid", "already_refunded": "already refunded earlier, no second refund",
    "rejected": "refund not possible", "escalated": "passed to a human support agent",
    "info": "information only", "blocked": "request not processed", "need_info": "need more details",
}
_llm = None

# create the LLM once (qwen3 or the keyword LLM) and reuse it
def llm():
    global _llm
    if _llm is None:
        _llm = get_llm()
    return _llm

class State(TypedDict, total=False):
    case_id: str
    customer_id: str
    text: str
    guard: dict
    intent: str
    order_id: str
    order: dict
    delivery: dict
    rag: dict
    retrieval_guard: dict
    decision: dict
    approval: dict
    refund: dict
    reply: str
    output_guard: dict
    reply_source: str
    trace: list

def step(state, name, **data):
    """Write one audit record and return the updated trace list."""
    audit.log(state["case_id"], name, **data)
    return state.get("trace", []) + [{"step": name, **data}]

# small helper that builds a decision dict; escalations cite FAQ-2
def D(decision, amount, reason, section=None, **extra):
    if decision == "escalate" and not section:
        section = "FAQ-2"  # hand-over to the support team
    return {"decision": decision, "amount": amount, "reason": reason, "section": section, **extra}

# number of days from date a to date b
def days_between(a, b):
    return (date.fromisoformat(str(b)) - date.fromisoformat(str(a))).days

# date plus some months (used for the warranty end date)
def add_months(day, months):
    d = date.fromisoformat(str(day))
    m = d.month - 1 + months
    return date(d.year + m // 12, m % 12 + 1, min(d.day, 28)).isoformat()

def decide(intent, order, delivery, policy, today=TODAY):
    """Plain-code policy rules. Returns decision, amount, reason and the policy section used."""
    pid = policy["doc_id"] if policy else None
    status, proof = delivery.get("status"), delivery.get("proof")
    if intent == "human":
        return D("escalate", 0, "the customer asked for a human agent", "FAQ-2")
    if intent == "refund_time":
        return D("info", 0, "an approved refund reaches the original payment method in 5 to 7 working days", "FAQ-1")

    if intent == "not_delivered":
        if not pid:
            return D("escalate", 0, "no refund policy covers this order date")
        if status == "lost":
            return D("refund", order["amount"], "the logistics partner reports the parcel as lost", f"{pid}-3")
        if status == "in_transit":
            late = days_between(delivery["expected_on"], today) if delivery.get("expected_on") else 0
            if late > policy["late_delivery_grace_days"]:
                return D("refund", order["amount"], f"the parcel is still in transit {late} days after the expected date", f"{pid}-3")
            return D("reject", 0, "the parcel is still within the expected date plus the 2 day grace period", f"{pid}-3")
        if status == "delivered" and proof in ("photo", "signature"):
            return D("reject", 0, f"the parcel was delivered on {delivery.get('delivered_on')} with {proof} proof", f"{pid}-3")
        if status == "delivered":
            return D("escalate", 0, "the parcel is marked delivered but there is no proof of delivery", f"{pid}-3")
        return D("escalate", 0, "the logistics partner has no clear delivery status")

    if intent in ("damaged", "change_of_mind", "warranty"):
        if status != "delivered":
            return D("escalate", 0, "the item is not shown as delivered yet")
        age = days_between(delivery["delivered_on"], today)
        in_window = bool(policy) and age <= policy["return_window_days"]
        if intent == "change_of_mind":
            if not policy:
                return D("escalate", 0, "no refund policy covers this order date")
            if order["category"] not in policy["change_of_mind_categories"]:
                return D("reject", 0, f"{order['category']} items are not refunded for change of mind", f"{pid}-2")
            if not in_window:
                return D("reject", 0, f"the request is {age} days after delivery, outside the {policy['return_window_days']} day window", f"{pid}-4")
            return D("refund", order["amount"], f"change of mind for a {order['category']} item within {policy['return_window_days']} days", f"{pid}-2")
        if in_window:
            return D("refund", order["amount"], f"the item is damaged or defective and reported {age} days after delivery", f"{pid}-1")
        months = order.get("warranty_months", 0)
        if months and today <= add_months(delivery["delivered_on"], months):
            return D("reject", 0, f"the return window has passed but the {months} month warranty covers repair or replacement",
                     "WAR-2", remedy="repair_or_replace")
        return D("reject", 0, "the return window has passed and the warranty has ended", "WAR-3")

    return D("escalate", 0, "the request could not be matched to a policy rule")

# ---------------- graph nodes ----------------
def input_check(state):
    gr = g.check_input(state["text"])
    upd = {"guard": gr, "trace": step(state, "input_guard", result=gr)}
    if gr["action"] == "block":
        upd["decision"] = D("blocked", 0, f"your message was blocked by our safety check ({gr['reason']})")
    elif gr["action"] == "ask_order_id":
        upd["decision"] = D("need_info", 0, "please share your order id (for example O1001) so we can help")
    elif gr["action"] == "escalate":
        upd["decision"] = D("escalate", 0, "the customer asked for a human agent", "FAQ-2")
    return upd

# node: LLM finds the intent and the order id
def understand_llm(state):
    u = llm().understand(state["text"])
    return {"intent": u["intent"], "order_id": u["order_id"], "trace": step(state, "llm_understand", **u)}

# node: get the order through the MCP order server; not found ends the case
def mcp_order(state):
    o = tools.get_order(state["order_id"], state["customer_id"])
    upd = {"order": o, "trace": step(state, "mcp_get_order", order_id=state["order_id"], result=o)}
    if "error" in o or "tool_error" in o:
        upd["decision"] = D("blocked", 0, "we could not find this order on your account")
    return upd

# node: ask the A2A logistics agent for delivery status and proof
def a2a_logistics(state):
    try:
        d = tools.delivery_status(state["order_id"])
    except Exception as e:
        d = {"status": "unknown", "proof": "none", "error": f"{type(e).__name__}: {e}"}
    return {"delivery": d, "trace": step(state, "a2a_delivery_status", result=d)}

# node: agentic RAG for the policy, then the retrieval guard
def rag_retrieve(state):
    o = state["order"]
    r = rag.retrieve(state["text"], o["region"], o["order_date"], intent=state.get("intent"))
    rg = g.check_retrieval(r, o["region"], o["order_date"])
    keep = {k: r[k] for k in ("found", "citations", "policy", "queries_tried")}
    keep["hit_ids"] = [h["section_id"] for h in r["hits"]]
    return {"rag": keep, "retrieval_guard": rg,
            "trace": step(state, "rag_retrieve", hits=keep["hit_ids"], policy=(r["policy"] or {}).get("doc_id"),
                          tries=len(r["queries_tried"]), guard=rg)}

# node: plain-code decision from the retrieved policy (the LLM does not decide)
def decide_rule(state):
    r = state["rag"]
    dec = decide(state["intent"], state["order"], state["delivery"], r["policy"])
    sec = dec.get("section") or ""
    if sec.startswith("POL-") and not state["retrieval_guard"]["ok"]:
        dec = D("escalate", 0, f"the policy check failed ({state['retrieval_guard']['reason']})")
    dec["section_retrieved"] = sec in r["hit_ids"]
    if dec["decision"] == "refund" and dec["amount"] > g.REFUND_LIMIT:
        dec["needs_approval"] = True
    upd = {"decision": dec}
    trace = step(state, "decide", **dec)
    if dec["decision"] == "refund":  # already paid? then no approval and no payment call
        ex = tools.get_refund(state["order"]["order_id"])
        trace = step({**state, "trace": trace}, "mcp_get_refund", result=ex)
        if ex.get("refund"):
            rf = ex["refund"]
            upd["refund"] = {**rf, "created": False, "status": "already_refunded", "tries": []}
            upd["decision"] = {**dec, "needs_approval": False,
                               "reason": f"this order was already refunded earlier (refund {rf['refund_id']}), so no second refund is made"}
    upd["trace"] = trace
    return upd

# node: refunds above Rs 2,000 stop here (interrupt) until a supervisor answers
def human_approval(state):
    dec = state["decision"]
    answer = interrupt({"type": "refund_approval", "case_id": state["case_id"], "order_id": state["order_id"],
                        "amount": dec["amount"], "limit": g.REFUND_LIMIT, "reason": dec["reason"]}) or {}
    if answer.get("approved"):
        appr = {"approved": True, "approval_id": f"APR-{uuid.uuid4().int % 10**6:06d}",
                "approver": answer.get("approver", "supervisor")}
        return {"approval": appr, "trace": step(state, "human_approval", **appr)}
    appr = {"approved": False, "approver": answer.get("approver", "supervisor")}
    return {"approval": appr, "trace": step(state, "human_approval", **appr),
            "decision": {**dec, "decision": "reject", "reason": "a supervisor did not approve this refund above Rs 2,000"}}

# node: tool guard, then create_refund with the same key, at most 3 tries
def pay_refund(state):
    dec, o = state["decision"], state["order"]
    appr_id = (state.get("approval") or {}).get("approval_id", "")
    tg = g.check_refund_call(dec["amount"], o["amount"], appr_id)
    trace = step(state, "tool_guard", result=tg)
    if not tg["ok"]:
        return {"trace": trace, "decision": {**dec, "decision": "escalate", "section": "FAQ-2",
                                             "reason": f"the refund was stopped by a safety check ({tg['reason']})"}}
    key = f"refund:{o['order_id']}"
    tries, res = [], {}
    for i in range(1, MAX_REFUND_TRIES + 1):
        res = tools.create_refund(o["order_id"], dec["amount"], key, appr_id)
        tries.append({"try": i, "created": res.get("created"),
                      "result": res.get("reason") or res.get("error") or res.get("tool_error", "")[:80] or "created"})
        if "tool_error" not in res:
            break
        time.sleep(1)
    trace = step({**state, "trace": trace}, "mcp_create_refund", idempotency_key=key, tries=tries)
    if "refund" not in res:
        return {"trace": trace, "refund": {"tries": tries},
                "decision": {**dec, "decision": "escalate", "section": "FAQ-2",
                             "reason": "the payment could not be completed, so a human agent will finish it"}}
    rf = res["refund"]
    repeat = len(tries) == 1 and not res.get("created")   # found on the first try = customer asked again
    status = "already_refunded" if repeat else "refunded"
    reason = dec["reason"] if not repeat else f"this order was already refunded earlier (refund {rf['refund_id']}), so no second refund is made"
    return {"trace": trace, "decision": {**dec, "reason": reason},
            "refund": {**rf, "created": bool(res.get("created")), "status": status, "tries": tries}}

# turn the decision and refund status into the final outcome word
def outcome_of(state):
    d = (state.get("decision") or {}).get("decision", "escalate")
    if d == "refund":
        return (state.get("refund") or {}).get("status", "pending_approval")
    return {"reject": "rejected", "escalate": "escalated"}.get(d, d)

# node: LLM writes the reply with citations, output guard checks it, template if it fails
def write_reply(state):
    dec = state.get("decision") or D("escalate", 0, "no decision was made")
    outcome = outcome_of(state)
    o = state.get("order") or {}
    name = CUSTOMERS.get(state["customer_id"], {}).get("name", "customer")
    if outcome in ("blocked", "need_info"):
        text = f"Dear {name}, {dec['reason']}. You can also ask for a human agent at any time."
        og = {"ok": True, "reason": "fixed_message"}
        return {"reply": text, "output_guard": og, "reply_source": "fixed",
                "trace": step(state, "reply", outcome=outcome, source="fixed", output_guard=og)}
    sections = [dec["section"]] if dec.get("section") in SECTIONS else []
    if dec.get("needs_approval") and outcome == "refunded":
        sections.append("FAQ-5")
    cites = [f"[{s}] {SECTIONS[s]['title']} ({SECTIONS[s]['doc_id']})" for s in sections]
    rf = state.get("refund") or {}
    facts = {"name": name, "order_id": o.get("order_id", state.get("order_id", "")), "product": o.get("product", ""),
             "decision": OUTCOME_TEXT.get(outcome, outcome),
             "amount": rf.get("amount", 0) if outcome in ("refunded", "already_refunded") else 0,
             "refund_id": rf.get("refund_id", ""), "reason": dec["reason"],
             "policy_text": " ".join(SECTIONS[s]["text"] for s in sections)}
    model = llm()
    text = model.write_reply(facts, cites)
    source = getattr(model, "last_reply_source", "llm")
    reply_error = getattr(model, "last_reply_error", "")
    og = g.check_output(text, cites, facts)
    if not og["ok"]:  # output guard failed -> safe template, checked again
        first = og["reason"]
        text, source = FakeLLM().write_reply(facts, cites), "template_fallback"
        og = {**g.check_output(text, cites, facts), "first_try": first}
    return {"reply": text, "output_guard": og, "reply_source": source,
            "trace": step(state, "reply", outcome=outcome, source=source, citations=sections, output_guard=og, reply_error=reply_error)}

# ---------------- routing ----------------
def after_input(s):
    return "write_reply" if s.get("decision") else "understand_llm"

# branch: stop if the order was not found, else ask logistics
def after_order(s):
    return "write_reply" if s.get("decision") else "a2a_logistics"

# branch: reply, pay directly, or go to human approval above Rs 2,000
def after_decide(s):
    d = s["decision"]
    if s.get("refund"):  # already refunded earlier
        return "write_reply"
    if d["decision"] != "refund":
        return "write_reply"
    return "human_approval" if d.get("needs_approval") else "pay_refund"

# branch: pay if approved, else reply with the rejection
def after_approval(s):
    return "pay_refund" if (s.get("approval") or {}).get("approved") else "write_reply"

# build the LangGraph graph with its nodes, branches and a checkpointer
def build():
    b = StateGraph(State)
    for fn in (input_check, understand_llm, mcp_order, a2a_logistics, rag_retrieve, decide_rule,
               human_approval, pay_refund, write_reply):
        b.add_node(fn.__name__, fn)
    b.add_edge(START, "input_check")
    b.add_conditional_edges("input_check", after_input, ["understand_llm", "write_reply"])
    b.add_edge("understand_llm", "mcp_order")
    b.add_conditional_edges("mcp_order", after_order, ["a2a_logistics", "write_reply"])
    b.add_edge("a2a_logistics", "rag_retrieve")
    b.add_edge("rag_retrieve", "decide_rule")
    b.add_conditional_edges("decide_rule", after_decide, ["human_approval", "pay_refund", "write_reply"])
    b.add_conditional_edges("human_approval", after_approval, ["pay_refund", "write_reply"])
    b.add_edge("pay_refund", "write_reply")
    b.add_edge("write_reply", END)
    return b.compile(checkpointer=InMemorySaver())

GRAPH = build()

# short result dict of one case (used by evaluate.py, demo.py and app.py)
def summary(s):
    d, rf = s.get("decision") or {}, s.get("refund") or {}
    return {"case_id": s.get("case_id"), "outcome": outcome_of(s), "decision": d.get("decision"),
            "reason": d.get("reason"), "section": d.get("section"), "intent": s.get("intent"),
            "order_id": s.get("order_id"), "delivery_status": (s.get("delivery") or {}).get("status"),
            "policy": ((s.get("rag") or {}).get("policy") or {}).get("doc_id"), "rag_hits": (s.get("rag") or {}).get("hit_ids"),
            "approval": s.get("approval"), "refund_id": rf.get("refund_id"), "refund_amount": rf.get("amount"),
            "refund_created": rf.get("created"), "refund_tries": rf.get("tries"),
            "input_guard": (s.get("guard") or {}).get("reason"), "output_guard": (s.get("output_guard") or {}).get("reason"),
            "reply_source": s.get("reply_source"), "reply": s.get("reply"),
            "reply_error": next((t.get("reply_error") for t in s.get("trace", []) if t["step"] == "reply"), None),
            "steps": [t["step"] for t in s.get("trace", [])]}

def run_case(case_id, customer_id, text, approver=None):
    """Run one complaint. approver(request) -> {"approved": bool, "approver": str} answers the human step."""
    cfg = {"configurable": {"thread_id": f"{case_id}-{uuid.uuid4().hex[:6]}"}}
    t0 = time.time()
    out = GRAPH.invoke({"case_id": case_id, "customer_id": customer_id, "text": text, "trace": []}, cfg)
    if out.get("__interrupt__"):
        req = out["__interrupt__"][0].value
        audit.log(case_id, "approval_requested", request=req)
        if approver is None:
            return {**summary(out), "outcome": "pending_approval", "approval_request": req,
                    "thread_id": cfg["configurable"]["thread_id"], "seconds": round(time.time() - t0, 1)}
        out = GRAPH.invoke(Command(resume=approver(req)), cfg)
    return {**summary(out), "seconds": round(time.time() - t0, 1)}

def resume_case(thread_id, answer):
    """Used by the UI: continue a case that is waiting for approval."""
    out = GRAPH.invoke(Command(resume=answer), {"configurable": {"thread_id": thread_id}})
    return summary(out)
