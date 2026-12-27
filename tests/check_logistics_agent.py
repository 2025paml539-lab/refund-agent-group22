"""Start the logistics A2A agent, read its Agent Card, and call it through A2A tasks."""
import asyncio, subprocess, sys, time, uuid
import httpx
from google.protobuf.json_format import MessageToDict
import a2a.types as T
from a2a.client import ClientConfig, create_client

URL = "http://127.0.0.1:8765"

# build the A2A message that asks for one order's delivery status
def ask(order_id):
    return T.SendMessageRequest(message=T.Message(
        message_id=uuid.uuid4().hex, role=T.Role.ROLE_USER, parts=[T.Part(text=f"delivery status for {order_id}")]))

# read the Agent Card, then send tasks for a few orders and print the answers
async def main():
    card = httpx.get(URL + "/.well-known/agent-card.json").json()
    print("agent card:", card["name"], "| skills:", [s["id"] for s in card["skills"]],
          "| interface:", card["supportedInterfaces"][0]["protocolBinding"])
    config = ClientConfig(streaming=False, supported_protocol_bindings=['HTTP+JSON'])
    client = await create_client(URL, client_config=config)
    for oid in ["O1006", "O1008", "O1001", "O9999"]:
        task = None
        async for resp in client.send_message(ask(oid)):
            if resp.HasField("task"):
                task = resp.task
        data = [MessageToDict(p)["data"] for a in task.artifacts for p in a.parts]
        print(f"{oid}: task {task.id[:8]} state={T.TaskState.Name(task.status.state)} ->", data[0])

server = subprocess.Popen([sys.executable, "logistics_agent.py"])
try:
    for _ in range(40):
        try:
            httpx.get(URL + "/.well-known/agent-card.json", timeout=1); break
        except Exception:
            time.sleep(0.5)
    asyncio.run(main())
finally:
    server.terminate()
