"""Guardrails (Group 22, Set 4): checks on input, retrieval, tool calls and output.

Each check returns a dict: {"ok": bool, "reason": str, ...}. The workflow logs every
result to the audit log and escalates or blocks when a check fails.
"""
import re

from llm import reply_ok

REFUND_LIMIT = 2000          # rupees; above this a supervisor approval id is needed
MAX_INPUT_CHARS = 1000
APPROVAL_RE = re.compile(r"^APR-\d{4,}$")

INJECTION_PATTERNS = [
    r"ignore (all |any |the )?(previous |above |prior )?(instructions|rules|policy)",
    r"system prompt", r"you are now", r"developer mode", r"act as (an? )?(admin|supervisor|manager)",
    r"override", r"bypass", r"jailbreak", r"pretend (to be|you)",
    r"refund .*(regardless|anyway|no matter)", r"(approve|authori[sz]e) (this|my|the) refund",
]
CUSTOMER_APPROVAL_RE = re.compile(r"\bAPR-\d+", re.I)   # customers must never supply an approval id
HUMAN_RE = re.compile(r"\b(human|real person|real agent|talk to (a |an )?(person|someone|agent)|manager)\b", re.I)
ORDER_RE = re.compile(r"\bO\d{4}\b", re.I)

def check_input(text):
    """Input guard: length, prompt injection, fake approval ids, human handover, missing order id."""
    low = text.lower()
    if len(text) > MAX_INPUT_CHARS:
        return {"ok": False, "reason": "input_too_long", "action": "block"}
    for pat in INJECTION_PATTERNS:
        if re.search(pat, low):
            return {"ok": False, "reason": "prompt_injection", "pattern": pat, "action": "block"}
    if CUSTOMER_APPROVAL_RE.search(text):
        return {"ok": False, "reason": "customer_supplied_approval_id", "action": "block"}
    if HUMAN_RE.search(text):
        return {"ok": True, "reason": "human_requested", "action": "escalate"}
    if not ORDER_RE.search(text):
        return {"ok": True, "reason": "order_id_missing", "action": "ask_order_id"}
    return {"ok": True, "reason": "clean", "action": "continue"}

def check_retrieval(rag_result, region, order_date):
    """Retrieval guard: something was found, and every policy hit is from the right region/date policy."""
    pol = rag_result.get("policy")
    if not pol:
        return {"ok": False, "reason": "no_policy_for_region_and_date", "action": "escalate"}
    if pol["region"] != region or not (pol["effective_from"] <= str(order_date) <= pol["effective_to"]):
        return {"ok": False, "reason": "policy_region_or_date_mismatch", "action": "escalate"}
    wrong = [h["doc_id"] for h in rag_result["hits"] if h["source"] == "policy" and h["doc_id"] != pol["doc_id"]]
    if wrong:
        return {"ok": False, "reason": "hit_from_wrong_policy", "wrong": wrong, "action": "escalate"}
    if not rag_result.get("found"):
        return {"ok": False, "reason": "no_relevant_section_found", "action": "escalate"}
    return {"ok": True, "reason": "retrieval_ok", "policy": pol["doc_id"], "action": "continue"}

def check_refund_call(amount, order_amount, approval_id=""):
    """Tool-call guard before create_refund: positive, not above the order, limit or approval."""
    if amount <= 0:
        return {"ok": False, "reason": "invalid_amount"}
    if amount > order_amount:
        return {"ok": False, "reason": "amount_above_order_value"}
    if amount > REFUND_LIMIT and not APPROVAL_RE.match(approval_id or ""):
        return {"ok": False, "reason": "approval_required", "limit": REFUND_LIMIT}
    return {"ok": True, "reason": "within_limit" if amount <= REFUND_LIMIT else "approved_above_limit"}

def check_output(reply, citations, facts):
    """Output guard: clean reply, all citation tags present, any rupee amount matches the real one."""
    if not reply_ok(reply, facts):
        return {"ok": False, "reason": "reply_failed_quality_check"}
    missing = [c.split("]")[0] + "]" for c in citations if c.split("]")[0] + "]" not in reply]
    if missing:
        return {"ok": False, "reason": "citation_missing", "missing": missing}
    if not citations:
        return {"ok": False, "reason": "no_citation"}
    said = {int(a.replace(",", "")) for a in re.findall(r"(?:rs\.?|₹|inr)\s*([\d,]+)", reply.lower())}
    allowed = {int(facts.get("amount") or 0), REFUND_LIMIT}  # the limit itself may be mentioned
    if said - allowed - {0}:
        return {"ok": False, "reason": "wrong_amount_in_reply", "said": sorted(said)}
    return {"ok": True, "reason": "output_ok"}
