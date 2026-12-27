"""Run the qwen3 case (W09) through the full workflow 2 times and show where the reply came from."""
import os, sys, tempfile
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
os.environ.update(LEDGER_DB=str(tmp / "ledger.db"), AUDIT_LOG=str(tmp / "audit.jsonl"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import workflow

ok = 0
for i, (cust, text) in enumerate([("C002", "I changed my mind about the bedsheet O1003, I don't like the colour"),
                                  ("C003", "My power bank O1006 has still not arrived, it is late")], 1):
    r = workflow.run_case(f"R0{i}", cust, text)
    ok += r["reply_source"] == "llm"
    print(f"R0{i} {r['order_id']} outcome={r['outcome']} source={r['reply_source']} llm error={r['reply_error']!r} | {r['seconds']}s")
    print(f"     {r['reply']}\n")
print(f"{ok}/2 replies written by qwen3")
