"""Check the workflow's tool clients: MCP order lookup, A2A delivery status, MCP refund (temp ledger)."""
import os, sys, tempfile
from pathlib import Path
os.environ["LEDGER_DB"] = str(Path(tempfile.mkdtemp()) / "ledger_test.db")   # never touch the real ledger
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tools

results = []
# record and print one PASS / FAIL line
def check(name, ok, info=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} | {name} {info}")

o = tools.get_order("O1001", "C001")
check("MCP get_order own order", o.get("order_id") == "O1001", f"-> {o.get('product')} Rs {o.get('amount')} | {o.get('mcp_server')} {o.get('mcp_protocol')}")
o2 = tools.get_order("O1001", "C002")
check("MCP get_order other customer's order hidden", o2.get("error") == "order_not_found", f"-> {o2.get('error')}")

d = tools.delivery_status("O1006")
check("A2A delivery O1006 in transit", d.get("status") == "in_transit", f"-> {d.get('status')} expected {d.get('expected_on')} | {d.get('a2a_state')}")
d2 = tools.delivery_status("O1010")
check("A2A delivery O1010 delivered, no proof", d2.get("status") == "delivered" and d2.get("proof") == "none", f"-> {d2.get('status')} proof={d2.get('proof')}")

r1 = tools.create_refund("O1003", 899, "refund:O1003")
check("MCP create_refund first call creates", r1.get("created") is True, f"-> {r1.get('refund', {}).get('refund_id')}")
r2 = tools.create_refund("O1003", 899, "refund:O1003")
check("MCP create_refund retry does not pay twice", r2.get("created") is False and r2.get("reason") == "same_request_retried",
      f"-> {r2.get('reason')} same id: {r2.get('refund', {}).get('refund_id') == r1.get('refund', {}).get('refund_id')}")
r3 = tools.create_refund("O1002", 4499, "refund:O1002")
check("MCP create_refund above limit needs approval", r3.get("error") == "approval_required", f"-> {r3.get('error')}")

print(f"\n{sum(results)}/{len(results)} tool checks passed (temp ledger: {Path(os.environ['LEDGER_DB']).name})")
sys.exit(0 if all(results) else 1)
