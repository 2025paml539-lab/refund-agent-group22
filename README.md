# Customer support refund resolution agent (Agentic AI Assignment 2, Set 4, Group 22)

| Name | BITS ID | Main work |
|---|---|---|
| Nandhaluru Kishore | 2025paml539 | LangGraph workflow, MCP servers, A2A agent, integration, lab runs |
| Satya Prakash | 2025paml561 | knowledge base, agentic RAG, the 20 test cases, evaluation |
| Takkars Bhavani | 2025paml562 | guardrails, audit log, tests, Streamlit UI, screenshots |

GitHub: [https://github.com/2025paml539-lab/refund-agent-group22](https://github.com/2025paml539-lab/refund-agent-group22)

## What it does

A customer writes a complaint. Our agent reads it, fetches the order, asks the logistics partner about the delivery, finds the matching refund policy and then refunds, rejects or escalates. At the end it writes a reply that quotes the policy section. Refunds above Rs 2,000 stop and wait for a supervisor. A retry or a repeated request never pays twice.

```
complaint -> input guard -> LLM understands (intent, order id)
          -> MCP order server (get_order, only the caller's own orders)
          -> A2A logistics agent (delivery status + proof)
          -> agentic RAG (policy by region and date / FAQ / warranty, grade, rewrite, cite)
          -> decide (plain code, rule from the retrieved policy)
          -> refund > Rs 2,000 ? human approval (LangGraph interrupt)
          -> MCP payment server create_refund (tool guard, idempotency key, max 3 tries)
          -> LLM writes reply -> output guard -> customer        (every step goes to the audit log)
```

## Files

| File | What it is |
|---|---|
| workflow.py | LangGraph workflow (the main agent): branches, retry loop, human approval |
| orders_server.py | MCP server 1, read only: get_order, list_my_orders |
| payments_server.py | MCP server 2, write: create_refund (idempotent, SQLite ledger), get_refund |
| logistics_agent.py | A2A agent with its own Agent Card, skill delivery_status |
| tools.py | MCP client (protocol 2026-07-28) and A2A client |
| rag.py | agentic RAG over kb/ (route, filter by region and date, BM25, grade, rewrite, cite) |
| llm.py | Ollama qwen3:4b client and a keyword "fake" LLM for quick tests |
| guardrails.py | input, retrieval, tool-call and output checks (limit Rs 2,000) |
| audit.py | JSONL audit log |
| kb/ | refund policies (north v1, north v2, south v1), product FAQ, warranty terms |
| data/ | customers, orders, deliveries, one refund that already exists |
| cases.json | our 20 test cases with the expected decision and policy section |
| evaluate.py | runs the 20 cases and the double-refund test, writes TEST_RESULTS.json |
| demo.py | short terminal demo (refund, repeat, approval, prompt injection) |
| app.py | Streamlit UI with Approve / Reject buttons and the audit log |
| tests/ | one check script per part |
| evidence/ | lab outputs with date, host and commit, and lab screenshots |

## Setup

In the BITS lab (Ubuntu, Python 3.12, Ollama):

```
cd ~/workspace
git clone https://github.com/2025paml539-lab/refund-agent-group22.git
cd refund-agent-group22
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
ollama pull qwen3:4b
```

On Windows: `powershell -ExecutionPolicy Bypass -File setup.ps1`

## How to run

| Command | What happens |
|---|---|
| `python evaluate.py` | 20 cases with qwen3:4b (about 15 minutes on the lab CPU), writes TEST_RESULTS.json |
| `python evaluate.py --fake` | same 20 cases with the keyword LLM, a few seconds |
| `python evaluate.py --summary` | prints the summary of the last run |
| `python demo.py` | terminal demo, ends with "never pay twice: PASS" |
| `streamlit run app.py --server.address 127.0.0.1` | UI on http://localhost:8501 |
| `python tests/check_payments_server.py` | must-pass test for duplicate refunds (others are in tests/) |

The A2A logistics agent starts by itself on port 8765. We fix "today" to 2026-12-27 (env TODAY) so the results repeat.

## Results (qwen3:4b, BITS lab, 27 Dec 2026)

| Check | Result |
|---|---|
| Policy decision matches | **20/20** (target 18/20) |
| Policy section matches | 20/20 |
| By category | refund 5/5, approval 3/3, reject 5/5, escalate 2/2, repeat 2/2, guardrail 3/3 |
| Refunds above Rs 2,000 without approval | 0 |
| Orders refunded more than once | 0 |
| Double-refund test (2 repeats + 3 parallel) | PASS |
| Reply cites a source | 20/20 |
| Reply written by | qwen3 17, fixed guardrail text 3 |
| Average time per case | 43.5 s (CPU only, no GPU) |

Full numbers: [TEST_RESULTS.json](TEST_RESULTS.json). The lab console output is in evidence/.

## Limits we know about

- qwen3:4b on CPU is slow (about 45 s per case), so the UI shows a spinner.
- The LLM sometimes forgets the order or refund id in the reply. Our code adds it and logs `added_order_id` or `added_refund_id`.
- In one test reply qwen wrote a wrong extra sentence ("electronics are not refunded"). The decision was still right because the decision is made by code, not by the LLM.
- The data and policies are made up by us, because the brief gives no dataset.
