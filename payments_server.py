"""MCP server 2 - PAYMENT server. Write tool create_refund, safe to retry without paying twice.

How double refunds are made impossible (enforced here, not only in the agent):
  * ledger table: order_id UNIQUE and idempotency_key UNIQUE
  * BEGIN IMMEDIATE: two requests at the same moment cannot both write
  * same key again        -> existing refund returned, created=False (a retry)
  * other key, same order -> existing refund returned, created=False (a repeated request)
Limits: amount <= order value; above Rs 2,000 an approval id from the human step is required.
Test hook: if runtime/fail_once exists, the refund is saved and then the reply "times out" once.
"""
import datetime, json, os, sqlite3, uuid
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

BASE = Path(__file__).resolve().parent
ORDERS = {o["order_id"]: o for o in json.loads((BASE / "data" / "orders.json").read_text())}
SEED = json.loads((BASE / "data" / "refunds_seed.json").read_text())
DB = Path(os.environ.get("LEDGER_DB", BASE / "runtime" / "ledger.db"))
FAIL_ONCE = DB.parent / "fail_once"
AUTO_REFUND_LIMIT = 2000
COLS = ["refund_id", "order_id", "amount", "idempotency_key", "created_at", "approved_by"]
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)

mcp = MCPServer("payment-server")

# open the SQLite ledger; UNIQUE order_id and UNIQUE idempotency_key stop double refunds
def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB, timeout=30, isolation_level=None)
    con.execute("""CREATE TABLE IF NOT EXISTS refunds (
        refund_id TEXT PRIMARY KEY, order_id TEXT NOT NULL UNIQUE, amount INTEGER NOT NULL,
        idempotency_key TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, approved_by TEXT)""")
    for r in SEED:
        con.execute("INSERT OR IGNORE INTO refunds VALUES (?,?,?,?,?,?)", [r[c] for c in COLS])
    return con

@mcp.tool(annotations=WRITE)
def create_refund(order_id: str, amount: int, idempotency_key: str, approval_id: str = "") -> dict:
    """Pay a refund. Safe to retry: the same idempotency key, or a second request for an order that
    already has a refund, returns the existing refund and never pays twice."""
    order = ORDERS.get(order_id)
    if order is None:
        return {"created": False, "error": "order_not_found"}
    if not idempotency_key:
        return {"created": False, "error": "idempotency_key_required"}
    if amount <= 0 or amount > order["amount"]:
        return {"created": False, "error": "invalid_amount", "order_amount": order["amount"]}
    if amount > AUTO_REFUND_LIMIT and not approval_id.startswith("APR-"):
        return {"created": False, "error": "approval_required", "limit": AUTO_REFUND_LIMIT}

    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        hit = con.execute("SELECT * FROM refunds WHERE idempotency_key = ? OR order_id = ?",
                          (idempotency_key, order_id)).fetchone()
        if hit:
            con.execute("COMMIT")
            old = dict(zip(COLS, hit))
            reason = "same_request_retried" if old["idempotency_key"] == idempotency_key else "order_already_refunded"
            return {"created": False, "reason": reason, "refund": old}
        new = {"refund_id": "R-" + uuid.uuid4().hex[:8].upper(), "order_id": order_id, "amount": amount,
               "idempotency_key": idempotency_key, "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
               "approved_by": approval_id or None}
        con.execute("INSERT INTO refunds VALUES (?,?,?,?,?,?)", [new[c] for c in COLS])
        con.execute("COMMIT")
    except Exception:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()

    if FAIL_ONCE.exists():  # simulate: money sent, but the reply to the agent is lost
        FAIL_ONCE.unlink()
        raise RuntimeError("payment gateway timeout (simulated) - refund saved but reply lost")
    return {"created": True, "refund": new}

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

@mcp.tool(annotations=READ)
def get_refund(order_id: str) -> dict:
    """Read-only: return the refund already paid for this order, or refund=None."""
    con = connect()
    try:
        row = con.execute("SELECT * FROM refunds WHERE order_id = ?", (order_id,)).fetchone()
    finally:
        con.close()
    return {"refund": dict(zip(COLS, row)) if row else None}

if __name__ == "__main__":
    mcp.run()  # stdio
