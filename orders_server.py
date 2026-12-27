"""MCP server 1 - ORDER server. Read-only tools only (writes live in payments_server.py).

Guardrail: a customer can only see their own orders. Another customer's order gets the same
"not found" answer as a missing order, so the server does not even reveal that it exists.
Run on its own for testing:  python orders_server.py   (stdio transport)
"""
import json
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

DATA = Path(__file__).resolve().parent / "data"
ORDERS = {o["order_id"]: o for o in json.loads((DATA / "orders.json").read_text())}
CUSTOMERS = {c["customer_id"]: c for c in json.loads((DATA / "customers.json").read_text())}
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)

mcp = MCPServer("order-server")

@mcp.tool(annotations=READ_ONLY)
def get_order(order_id: str, customer_id: str) -> dict:
    """Return one order, but only if it belongs to the customer who is asking."""
    if customer_id not in CUSTOMERS:
        return {"error": "unknown_customer"}
    order = ORDERS.get(order_id.strip().upper())
    if order is None or order["customer_id"] != customer_id:
        return {"error": "order_not_found", "detail": "No order with this id for this customer."}
    return order

@mcp.tool(annotations=READ_ONLY)
def list_my_orders(customer_id: str) -> dict:
    """List all orders of one customer."""
    if customer_id not in CUSTOMERS:
        return {"error": "unknown_customer"}
    return {"orders": [o for o in ORDERS.values() if o["customer_id"] == customer_id]}

if __name__ == "__main__":
    mcp.run()  # stdio
