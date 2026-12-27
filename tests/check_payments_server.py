"""Must-pass test: retried or repeated requests never create a second refund."""
import asyncio, json, sqlite3, sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

DB = Path("runtime/ledger.db")
PARAMS = StdioServerParameters(command=sys.executable, args=["payments_server.py"])
results = []

def check(name, ok):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name)

async def call(session, **args):
    res = await session.call_tool("create_refund", args)
    if res.is_error:
        return {"tool_error": res.content[0].text}
    return json.loads(res.content[0].text)

async def one_shot(**args):  # a separate client + server process, used for the parallel test
    async with stdio_client(PARAMS) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            return await call(s, **args)

async def main():
    DB.unlink(missing_ok=True)
    async with stdio_client(PARAMS) as (r, w):
        async with ClientSession(r, w) as s:
            init = await s.initialize()
            t = (await s.list_tools()).tools[0]
            print("server:", init.server_info.name, "| protocol:", init.protocol_version,
                  "| tool:", t.name, "| read_only:", t.annotations.read_only_hint)

            a = await call(s, order_id="O1001", amount=1499, idempotency_key="refund:O1001")
            check("first refund O1001 is created", a.get("created") is True)
            b = await call(s, order_id="O1001", amount=1499, idempotency_key="refund:O1001")
            check("same request again -> no new refund, same id",
                  b.get("created") is False and b["refund"]["refund_id"] == a["refund"]["refund_id"])
            c = await call(s, order_id="O1001", amount=1499, idempotency_key="another-key")
            check("other key, same order -> no new refund", c.get("created") is False and c.get("reason") == "order_already_refunded")
            d = await call(s, order_id="O1012", amount=1199, idempotency_key="refund:O1012")
            check("O1012 refunded before (seed) -> no new refund", d.get("created") is False)
            e = await call(s, order_id="O1002", amount=4499, idempotency_key="refund:O1002")
            check("Rs 4,499 without approval -> refused", e.get("error") == "approval_required")
            f = await call(s, order_id="O1002", amount=4499, idempotency_key="refund:O1002", approval_id="APR-TEST-1")
            check("Rs 4,499 with human approval -> created", f.get("created") is True)
            g = await call(s, order_id="O1003", amount=5000, idempotency_key="refund:O1003")
            check("amount above order value -> refused", g.get("error") == "invalid_amount")

            Path("runtime/fail_once").touch()
            h1 = await call(s, order_id="O1008", amount=399, idempotency_key="refund:O1008")
            h2 = await call(s, order_id="O1008", amount=399, idempotency_key="refund:O1008")
            check("timeout after paying, then retry -> retry finds the existing refund",
                  "tool_error" in h1 and h2.get("created") is False and h2.get("reason") == "same_request_retried")

    par = await asyncio.gather(*[one_shot(order_id="O1006", amount=999, idempotency_key="refund:O1006") for _ in range(3)])
    check("3 requests at the same time -> exactly 1 created", sum(1 for x in par if x.get("created")) == 1)

    con = sqlite3.connect(DB)
    dup = con.execute("SELECT order_id, COUNT(*) FROM refunds GROUP BY order_id HAVING COUNT(*) > 1").fetchall()
    rows = con.execute("SELECT order_id, amount, refund_id FROM refunds ORDER BY order_id").fetchall()
    check("ledger: no order has more than one refund", dup == [])
    print("ledger:", rows)
    print(f"\n{sum(results)}/{len(results)} checks passed")

asyncio.run(main())
