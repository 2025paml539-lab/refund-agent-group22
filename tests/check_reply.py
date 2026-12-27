"""Check that qwen3:4b writes a clean customer reply with the citation (or falls back to the template)."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from llm import OllamaLLM, reply_ok

CASES = [
    ({"name": "Asha", "order_id": "O1001", "product": "headphones", "decision": "refunded", "amount": 1499,
      "refund_id": "R-TEST-0001", "reason": "item arrived damaged within 14 days",
      "policy_text": "A full refund is given for a damaged item within 14 days of delivery."},
     ["[POL-NORTH-V2-1] Damaged, defective or wrong item (POL-NORTH-V2)"]),
    ({"name": "Asha", "order_id": "O1002", "product": "smartwatch", "decision": "rejected", "amount": 0,
      "refund_id": "", "reason": "electronics are not refunded for change of mind",
      "policy_text": "Electronics and appliances are not refunded for change of mind."},
     ["[POL-NORTH-V2-2] Change of mind (POL-NORTH-V2)"]),
]
llm = OllamaLLM()
for facts, cites in CASES:
    t0 = time.time()
    reply = llm.write_reply(facts, cites)
    tag = cites[0].split("]")[0] + "]"
    print(f"--- {facts['order_id']} {facts['decision']} | source={llm.last_reply_source} | {time.time() - t0:.1f}s")
    print(reply)
    print(f"citation present: {tag in reply} | reply_ok: {reply_ok(reply, facts)}\n")
