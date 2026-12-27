"""Tool clients for the workflow (Group 22, Set 4).

MCP (protocol 2026-07-28, mcp 2.x Client):
  get_order      -> orders_server.py   (read-only)
  create_refund  -> payments_server.py (write, idempotent)
A2A:
  delivery_status -> logistics partner agent on port 8765 (started here if it is not running)
"""
import asyncio
import atexit
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import a2a.types as T
from a2a.client import ClientConfig, create_client
from google.protobuf.json_format import MessageToDict
from mcp import StdioServerParameters
from mcp.client.client import Client

BASE = Path(__file__).resolve().parent
A2A_URL = os.getenv("LOGISTICS_URL", "http://127.0.0.1:8765")
_agent_proc = None

def _params(script):
    # pass our environment so LEDGER_DB etc. reach the server process
    return StdioServerParameters(command=sys.executable, args=[str(BASE / script)], env=dict(os.environ))

# open an MCP session to one server, call one tool, add server name and protocol
async def _call(script, tool, args):
    async with Client(_params(script)) as c:
        res = await c.call_tool(tool, args)
        if res.is_error:
            return {"tool_error": res.content[0].text if res.content else "unknown tool error"}
        return {**json.loads(res.content[0].text), "mcp_server": c.server_info.name, "mcp_protocol": c.protocol_version}

# MCP order server: get one order of this customer
def get_order(order_id, customer_id):
    return asyncio.run(_call("orders_server.py", "get_order", {"order_id": order_id, "customer_id": customer_id}))

# MCP payment server: create the refund (safe to retry with the same key)
def create_refund(order_id, amount, idempotency_key, approval_id=""):
    return asyncio.run(_call("payments_server.py", "create_refund", {
        "order_id": order_id, "amount": int(amount), "idempotency_key": idempotency_key, "approval_id": approval_id}))

# True when the A2A logistics agent answers with its Agent Card
def _agent_up():
    try:
        return httpx.get(A2A_URL + "/.well-known/agent-card.json", timeout=1).status_code == 200
    except Exception:
        return False

def ensure_logistics_agent():
    """Start the A2A logistics agent in the background if it is not already running."""
    global _agent_proc
    if _agent_up():
        return
    _agent_proc = subprocess.Popen([sys.executable, str(BASE / "logistics_agent.py")],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    atexit.register(_agent_proc.terminate)
    for _ in range(40):
        if _agent_up():
            return
        time.sleep(0.5)
    raise RuntimeError("logistics A2A agent did not start on " + A2A_URL)

# send an A2A task to the logistics agent and read the delivery data from the result
async def _ask_logistics(order_id):
    client = await create_client(A2A_URL, client_config=ClientConfig(
        streaming=False, supported_protocol_bindings=["HTTP+JSON"]))
    req = T.SendMessageRequest(message=T.Message(message_id=uuid.uuid4().hex, role=T.Role.ROLE_USER,
                                                 parts=[T.Part(text=f"delivery status for {order_id}")]))
    task = None
    async for resp in client.send_message(req):
        if resp.HasField("task"):
            task = resp.task
    data = [MessageToDict(p)["data"] for a in task.artifacts for p in a.parts]
    return {**data[0], "a2a_task_id": task.id, "a2a_state": T.TaskState.Name(task.status.state)}

# A2A: start the logistics agent if needed and ask for the delivery status
def delivery_status(order_id):
    ensure_logistics_agent()
    return asyncio.run(_ask_logistics(order_id))

def get_refund(order_id):
    """Read-only ledger lookup (payment MCP server): the refund already paid for this order, if any."""
    return asyncio.run(_call("payments_server.py", "get_refund", {"order_id": order_id}))
