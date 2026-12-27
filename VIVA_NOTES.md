# Viva notes (Group 22, Set 4)

## Everyone should know
- The LLM (qwen3:4b) only understands the complaint and writes the reply. The decision is Python code (decide() in workflow.py) using the policy section found by RAG. That is why the result is 20/20 and the same every run.
- Never pay twice: same idempotency key `refund:<order_id>` on every try, UNIQUE order_id and UNIQUE key in the SQLite ledger, BEGIN IMMEDIATE, and an existing refund is returned instead of making a new one.
- Rs 2,000 limit: checked by the tool guard in the agent and again inside the payment server. Above the limit the graph stops at human_approval (LangGraph interrupt) and continues with resume_case.
- Final numbers: 20/20 decisions, 20/20 sections, 0 over-limit refunds, 0 duplicates, double-refund test PASS, 20/20 citations, 43.5 s per case.

## Kishore (workflow, MCP, A2A)
- Why two MCP servers? Read (orders) and write (payments) are split, so the order server can never move money.
- How do we know it is protocol 2026-07-28? mcp 2.x with the new Client; the older ClientSession fell back to 2025-11-25. Every logged tool result shows mcp_protocol 2026-07-28.
- What is the bounded loop? pay_refund tries create_refund at most 3 times with the same key, then escalates.
- What if the payment worked but the reply was lost? We simulate it with runtime/fail_once. The retry sends the same key and gets the saved refund back, so there is still one refund.
- A2A: logistics_agent.py on port 8765, Agent Card at /.well-known/agent-card.json, skill delivery_status, called as a task. The task id is in the audit log.

## Satya (RAG, test cases, evaluation)
- What makes the RAG "agentic"? It routes to policy / FAQ / warranty, filters the policy by region and order date, grades the hits (at least 2 words and 25% overlap), rewrites the query up to 2 times, and cites or says not found.
- Why BM25 and not embeddings? The kb is small and structured, there is no GPU in the lab, and BM25 is easy to check by hand.
- Policy by date: north v1 (30 days) covers orders up to 30 Nov 2026 and north v2 (14 days) covers orders from 1 Dec 2026. E05 uses v1, E01 uses v2.
- The 20 cases: 5 refund, 3 approval, 5 reject, 2 escalate, 2 repeat, 3 guardrail. Each case has the expected outcome and the expected section, so we check both.
- evaluate.py also runs the double-refund test (2 repeats + 3 parallel) and writes TEST_RESULTS.json.

## Bhavani (guardrails, audit, tests, UI)
- Four guardrails: input (injection, fake APR id, human request, missing order id, length), retrieval (right policy for region and date), tool call (amount, limit, approval id) and output (citations present, amounts correct).
- E18 prompt injection, E19 another customer's order, E20 customer types an approval id: all three are blocked.
- Audit log: one JSONL line per step with time, case id, step and result. The UI shows it as a table.
- Tests: one check script per part in tests/. check_payments_server.py is the must-pass duplicate refund test.
- UI: Streamlit app.py. It uses its own ledger in runtime/ui, so the evaluation ledger is not touched. Above Rs 2,000 it shows Approve / Reject buttons that call resume_case.
