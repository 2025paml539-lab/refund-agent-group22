"""A2A agent - LOGISTICS PARTNER. A separate agent with its own Agent Card, called through A2A tasks.

Skill "delivery_status": given an order id, returns the delivery status and the proof of delivery
(signature / photo / none) as a data artifact on the task.
Run:  python logistics_agent.py     -> http://127.0.0.1:8765 , card at /.well-known/agent-card.json
"""
import inspect, json, re
from pathlib import Path

import uvicorn
from google.protobuf.json_format import MessageToDict
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

import a2a.types as T
from a2a.helpers import get_message_text, new_data_part, new_task
from a2a.server.agent_execution import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_rest_routes
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater

HOST, PORT = "127.0.0.1", 8765
URL = f"http://{HOST}:{PORT}"
DELIVERIES = {d["order_id"]: d for d in json.loads((Path(__file__).resolve().parent / "data" / "deliveries.json").read_text())}

CARD = T.AgentCard(
    name="logistics-partner-agent",
    description="Logistics partner. Reports the delivery status of an order and the proof of delivery.",
    version="1.0.0",
    supported_interfaces=[T.AgentInterface(url=URL, protocol_binding="HTTP+JSON", protocol_version="1.0")],
    capabilities=T.AgentCapabilities(streaming=False, push_notifications=False),
    default_input_modes=["text/plain"],
    default_output_modes=["application/json"],
    skills=[T.AgentSkill(
        id="delivery_status", name="Delivery status and proof",
        description="Give an order id (e.g. O1006). Returns status (delivered / in_transit / lost), date and proof.",
        tags=["logistics", "delivery", "proof"], examples=["delivery status for O1006"])],
)

# await x only if it is awaitable (a2a-sdk mixes sync and async calls)
async def aw(x):
    return await x if inspect.isawaitable(x) else x

class LogisticsExecutor(AgentExecutor):
    # handle one A2A task: read the order id, look up the delivery, return it as an artifact
    async def execute(self, context, event_queue):
        if getattr(context, "current_task", None) is None:
            await aw(event_queue.enqueue_event(new_task(context.task_id, context.context_id, T.TaskState.TASK_STATE_SUBMITTED)))
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await aw(updater.start_work())
        text = get_message_text(context.message) or ""
        m = re.search(r"O\d{4}", text.upper())
        record = DELIVERIES.get(m.group(0)) if m else None
        result = record or {"order_id": m.group(0) if m else None, "status": "unknown", "proof": "none",
                            "error": "no delivery record for this order"}
        await aw(updater.add_artifact([new_data_part(result)], name="delivery_status"))
        await aw(updater.complete())

    # cancel a running A2A task
    async def cancel(self, context, event_queue):
        await aw(TaskUpdater(event_queue, context.task_id, context.context_id).cancel())

# serve our Agent Card at /.well-known/agent-card.json
async def agent_card(request):
    return JSONResponse(MessageToDict(CARD))

handler = DefaultRequestHandler(agent_executor=LogisticsExecutor(), task_store=InMemoryTaskStore(), agent_card=CARD)
app = Starlette(routes=[Route("/.well-known/agent-card.json", agent_card)] + list(create_rest_routes(handler)))

if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
