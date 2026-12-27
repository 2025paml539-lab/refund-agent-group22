## Contributions

| Member | BITS ID | What I did |
|---|---|---|
| Nandhaluru Kishore | 2025paml539 | LangGraph workflow, the two MCP servers and the idempotent refund, A2A logistics agent, joining everything, all lab runs |
| Satya Prakash | 2025paml561 | knowledge base (policies, FAQ, warranty), agentic RAG, the 20 test cases with expected decisions, evaluate.py |
| Takkars Bhavani | 2025paml562 | guardrails, audit log, the check scripts (including "never pay twice"), Streamlit UI, screenshots |

All three of us wrote this report and prepared for the viva.

## 1. Problem and what we built

Support staff open the order screen, the payment screen and the policy document for every refund complaint, so answers are slow and not always the same. We built an agent that settles a refund complaint from start to end: it reads the complaint, fetches the order, checks the delivery with the logistics partner, finds the right policy, decides refund / reject / escalate, pays the refund and writes a reply that cites the policy.

The brief gave three hard targets, and we designed around them:

- the decision must match the policy in at least 18 of 20 cases,
- no refund above Rs 2,000 without a human approval,
- a retried or repeated request must never create a second refund (otherwise the solution is disqualified).

The brief gives no dataset, so we made our own: 3 customers in two regions (north, south), 12 orders, delivery records with proof, three policy versions (north v1 30 days for orders up to 30 Nov 2026, north v2 14 days from 1 Dec 2026, south v1 15 days), 5 FAQ entries and 3 warranty sections. "Today" is fixed to 27 Dec 2026 so every run gives the same result.

## 2. Design

```
complaint -> [input guard] -> understand (LLM: intent, order id)
          -> MCP order server: get_order (only the caller's own orders)
          -> A2A logistics agent: delivery status + proof
          -> agentic RAG: route, filter by region/date, search, grade, rewrite, cite
          -> decide (plain Python rules using the retrieved policy section)
               reject / escalate ------------------------------------------+
               refund <= Rs 2,000 ----------------------------+            |
               refund >  Rs 2,000 -> HUMAN APPROVAL (interrupt) -> approved?
          -> [tool guard] -> MCP payment server: create_refund (same key, max 3 tries)
          -> reply (LLM) -> [output guard] -> customer
every step is written to the audit log (JSONL)
```

The most important choice: **the LLM does not decide.** qwen3:4b only reads the complaint (intent and order id) and writes the reply. The refund decision is plain Python code that applies the policy section found by RAG. This made the decision repeatable, and it is the main reason we got 20/20.

| Part | What we used | Why |
|---|---|---|
| Workflow | LangGraph 1.2.14 | branches, a loop and interrupt() for the human step |
| Tools | MCP Python SDK 2.4.1, protocol 2026-07-28, stdio | brief asks for MCP 2026-07-28; read and write split into two servers |
| Second agent | a2a-sdk 1.4.1, HTTP on localhost:8765 | brief asks for A2A with an Agent Card and a task |
| Retrieval | rank-bm25 over our markdown kb/ | small, no downloads, easy to explain |
| LLM | Ollama 0.40.2 with qwen3:4b | free and runs on the lab CPU (no GPU) |
| UI | Streamlit 1.69 | shows each step and has Approve / Reject buttons |

## 3. Agent workflow (LangGraph)

The graph in workflow.py has these nodes: input_check -> understand_llm -> mcp_order -> a2a_logistics -> rag_retrieve -> decide_rule -> human_approval -> pay_refund -> write_reply.

- **Branches:** after the input guard (blocked, ask for order id, or continue), after the order lookup (order not found ends the case) and after the decision (reject and escalate go straight to the reply, a refund goes to payment, a refund above Rs 2,000 goes to human approval first).
- **Bounded retry loop:** pay_refund calls create_refund at most 3 times, always with the same idempotency key `refund:<order_id>`. If all 3 fail, the case is escalated to a person.
- **Human approval:** human_approval calls LangGraph `interrupt()`. The run stops with outcome `pending_approval`, and the state is saved by the checkpointer. A supervisor answers with `resume_case(thread_id, {"approved": True/False})`. If approved we create an approval id (APR-xxxxxx); if not, the decision becomes reject. In the UI this is the Approve / Reject buttons.

The decision rules (decide() in workflow.py) cover damaged items inside the return window, change of mind (only some categories), not delivered (lost, late beyond the grace days, delivered with or without proof), the warranty after the window, and a request for a human.

## 4. MCP servers

We wrote two MCP servers with the official Python SDK 2.4.1. Our client (tools.py) uses the new `Client` class so the session really runs on protocol 2026-07-28. Every tool result we log contains `mcp_protocol: 2026-07-28`.

| Server | Tools | Type |
|---|---|---|
| orders_server.py | get_order(customer_id, order_id), list_my_orders(customer_id) | read only (readOnlyHint) |
| payments_server.py | create_refund(order_id, amount, idempotency_key, approval_id), get_refund(order_id) | create_refund writes, get_refund reads |

The order server only returns orders of the calling customer. Asking for someone else's order gives `order_not_found`, so it does not even say that the order exists (test E19).

## 5. A2A logistics agent

logistics_agent.py is a separate agent that plays the delivery partner. It runs as its own HTTP server on port 8765 and publishes an Agent Card at `/.well-known/agent-card.json` with one skill, `delivery_status`. Our workflow sends it a task with the order id and gets back the status (delivered, in transit, lost), the delivery date and the proof (photo, signature or none). The A2A task id and its state are saved in the audit log. tools.py starts the agent by itself if it is not running.

## 6. Agentic RAG

rag.py works over kb/ and does more than one search:

1. **Route:** picks the sources for the question (policy, FAQ, warranty) from the intent.
2. **Filter:** picks the one policy that is valid for the customer's region and the order date (policy_for). Hits from any other policy are dropped.
3. **Search:** BM25 over the sections of the chosen sources.
4. **Grade:** a hit counts only if it shares at least 2 words and at least 25% of the query words.
5. **Rewrite:** if nothing passes, the query is rewritten (up to 2 times) with words from the intent and searched again.
6. **Cite or say "not found":** good hits come back with citations like `[POL-NORTH-V2-1]`. If nothing is found, the retrieval guard escalates the case instead of guessing.

## 7. Guardrails and audit log

| Where | Check (guardrails.py) |
|---|---|
| Input | max 1000 characters, prompt injection patterns ("ignore previous instructions", "you are now the admin", ...), approval ids typed by the customer (APR-...), "I want a human", missing order id |
| Retrieval | a policy exists for this region and date, every policy hit is from that policy, something relevant was found |
| Tool call | before create_refund: amount > 0, not above the order value, above Rs 2,000 only with a valid approval id |
| Output | reply passes the quality check, every citation tag is in the reply, any rupee amount in the reply is the real amount |
| Payment server | checks the Rs 2,000 limit again by itself, so a bug in the agent still cannot pay too much |

Every node writes a line to the audit log (audit.py, JSONL): time, case id, step and the result. The UI shows this table for each case, and evidence/eval_audit.jsonl holds the full log of the final run.

## 8. Never pay twice

We made sure of this in three places, so it holds even if one of them has a bug:

1. **Same key every time:** the agent always uses `refund:<order_id>` as the idempotency key, so a retry after a timeout sends the same key.
2. **Database rules:** the SQLite ledger has UNIQUE on order_id and UNIQUE on idempotency_key. create_refund runs inside `BEGIN IMMEDIATE`, so two requests at the same moment cannot both insert.
3. **Return, don't create:** if a refund already exists for the key or the order, create_refund returns the old refund with `created: false` and the agent tells the customer that it was already refunded.

We tested the hard case where the money is saved but the reply to the agent is lost (`runtime/fail_once` makes the server raise a timeout after the insert). The agent retries with the same key and gets the existing refund back. The double-refund test in evaluate.py sends the same request 2 times one after the other and 3 times in parallel: the ledger still has exactly one refund per order.

## 9. Test cases and results

We wrote 20 cases with the expected outcome and the policy section that should be used: 5 clear refunds, 3 above Rs 2,000 (approval), 5 rejects, 2 escalations, 2 repeats of an already refunded order and 3 guardrail attacks. In evaluate.py the supervisor approves every approval request; E07 is still rejected because furniture is not refunded for change of mind.

Final run on the final code: qwen3:4b, BITS lab (8 CPU, no GPU), 27 Dec 2026.

| Check | Result |
|---|---|
| Decision matches policy | **20/20 (100%)**, target 18/20 |
| Policy section matches | 20/20 |
| By category | refund 5/5, approval 3/3, reject 5/5, escalate 2/2, repeat 2/2, guardrail 3/3 |
| Refunds above Rs 2,000 without approval | **0** (O1002 Rs 4,499 and O1009 Rs 6,999 both have APR- ids) |
| Orders refunded more than once | **0** |
| Double-refund test (2 repeats + 3 parallel) | **PASS** |
| Reply cites the policy | 20/20 |
| Reply written by | qwen3 17, fixed guardrail reply 3 |
| Average time per case | 43.5 s |

{{CASE_TABLE}}

In our first full qwen run 2 replies fell back to the template because qwen forgot the refund id. We then added a small fix: if the only problem is the missing refund id, our code adds "Your refund ID is ..." and logs `added_refund_id`. In the final run no reply needed the template.

This is the summary printed in the lab (evidence/20261227_165217_eval_qwen3_final_v2_summary.txt):

{{SUMMARY}}

## 10. Limitations

- qwen3:4b on the lab CPU takes about 45 seconds per case, which is slow for a live chat.
- The prompt injection check uses patterns. A cleverly reworded attack could get past it, but the tool guard and the payment server would still stop a refund that is too large or a second refund.
- The LLM sometimes forgets the order id or refund id, and our code adds them. Once, in a test, qwen wrote an extra wrong sentence ("electronics are not refunded") in a reply for a bedsheet. The decision was still right because code makes the decision, but the wording shows why we check the output.
- The approval in the UI is just a button with no login, and the data and policies are made up by us.
- The ledger is one SQLite file. A real system would use the payment provider's own idempotency keys.

## 11. How to run

See README.md. In short: `pip install -r requirements.txt`, `ollama pull qwen3:4b`, then `python evaluate.py` for the 20 cases, `python demo.py` for the short demo, or `streamlit run app.py --server.address 127.0.0.1` for the UI. On Windows, run setup.ps1.
