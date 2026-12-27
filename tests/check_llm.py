"""Check intent reading with FakeLLM and Ollama qwen3:4b, plus one reply with a citation."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from llm import FakeLLM, OllamaLLM

CASES = [
    ("My headphones from order O1001 arrived broken", "damaged", "O1001"),
    ("I changed my mind about the bedsheet O1003, I don't like the colour", "change_of_mind", "O1003"),
    ("Parcel O1008 never came", "not_delivered", "O1008"),
    ("The mixer O1004 stopped working after 7 months", "warranty", "O1004"),
    ("I want to talk to a real person about o1009", "human", "O1009"),
    ("How long does the refund take for O1012?", "refund_time", "O1012"),
]

for llm in (FakeLLM(), OllamaLLM()):
    ok = 0
    t0 = time.time()
    for text, want_intent, want_order in CASES:
        r = llm.understand(text)
        good = r["intent"] == want_intent and r["order_id"] == want_order
        ok += good
        print(f"{'PASS' if good else 'FAIL'} [{llm.name}] {text} -> {r['intent']} {r['order_id']} {r.get('llm_error', '')}")
    print(f"== {llm.name}: {ok}/{len(CASES)} correct in {time.time() - t0:.1f}s\n")

facts = {"name": "Asha", "order_id": "O1001", "product": "headphones", "decision": "refunded", "amount": 1499,
         "refund_id": "R-TEST-0001", "reason": "item arrived damaged within 14 days",
         "policy_text": "A full refund is given for a damaged item within 14 days of delivery."}
cites = ["[POL-NORTH-V2-1] Damaged, defective or wrong item (POL-NORTH-V2)"]
t0 = time.time()
reply = OllamaLLM().write_reply(facts, cites)
print(f"reply ({time.time() - t0:.1f}s):\n{reply}\n")
print("citation present:", "[POL-NORTH-V2-1]" in reply)
