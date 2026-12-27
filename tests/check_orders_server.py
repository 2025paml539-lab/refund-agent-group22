"""Start orders_server.py as a real MCP server (stdio) and call its tools with the mcp 2.x Client."""
import asyncio, json, sys
from mcp import StdioServerParameters
from mcp.client.client import Client

# list the order server tools and try own / other customer's orders
async def main():
    params = StdioServerParameters(command=sys.executable, args=["orders_server.py"])
    async with Client(params) as c:
        print("server:", c.server_info.name, "| protocol:", c.protocol_version)
        for t in (await c.list_tools()).tools:
            print("tool:", t.name, "| read_only:", t.annotations.read_only_hint)
        tests = [
            ("own order",            {"order_id": "O1001", "customer_id": "C001"}),
            ("other customer order", {"order_id": "O1003", "customer_id": "C001"}),
            ("missing order",        {"order_id": "O9999", "customer_id": "C001"}),
        ]
        for name, args in tests:
            out = json.loads((await c.call_tool("get_order", args)).content[0].text)
            print(f"{name:22s} ->", out.get("product") or out.get("error"))
        res = await c.call_tool("list_my_orders", {"customer_id": "C001"})
        print("list_my_orders C001   ->", [o["order_id"] for o in json.loads(res.content[0].text)["orders"]])

asyncio.run(main())
