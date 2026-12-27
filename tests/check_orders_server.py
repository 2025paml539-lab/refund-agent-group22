"""Start orders_server.py as a real MCP server (stdio) and call its tools as an MCP client."""
import asyncio, json, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    params = StdioServerParameters(command=sys.executable, args=["orders_server.py"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print("server:", init.server_info.name, "| protocol:", init.protocol_version)
            for t in (await session.list_tools()).tools:
                print("tool:", t.name, "| read_only:", t.annotations.read_only_hint)
            tests = [
                ("own order",            {"order_id": "O1001", "customer_id": "C001"}),
                ("other customer order", {"order_id": "O1003", "customer_id": "C001"}),
                ("missing order",        {"order_id": "O9999", "customer_id": "C001"}),
            ]
            for name, args in tests:
                res = await session.call_tool("get_order", args)
                out = json.loads(res.content[0].text)
                print(f"{name:22s} ->", out.get("product") or out.get("error"))
            res = await session.call_tool("list_my_orders", {"customer_id": "C001"})
            print("list_my_orders C001   ->", [o["order_id"] for o in json.loads(res.content[0].text)["orders"]])

asyncio.run(main())
