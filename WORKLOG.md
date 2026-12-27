# Work log

This file is the current status. If it and PROJECT_PLAN.md disagree, this file is right.

## 27 Dec 2026

- Read the brief (Set 4, Problem 4) and Assignment 1 (Set 6) for the group and the submission format.
  Group 22 = Kishore, Bhavani, Satya. A1 was submitted as one ZIP (code, README, requirements, setup.ps1,
  TEST_RESULTS.json, screenshots, report PDF + HTML), built with LangChain + Ollama + Streamlit.
- Instructor's advice: use the BITS lab for anything that needs Ollama, and push / pull through GitHub.
- Wrote PROJECT_PLAN.md and scripts/lab_check.sh. Laptop: Python 3.12 venv with mcp, a2a-sdk, langgraph,
  langchain-ollama, streamlit, rank-bm25.
## 27 Dec 2026 (later)
- Built and tested both MCP servers, the A2A logistics agent, agentic RAG, guardrails, audit log and the LangGraph workflow in the lab. Every check output is saved in evidence/.
- Wrote the 20 test cases and evaluate.py. The first qwen3:4b run gave 20/20 decisions, but 2 replies fell back to the template (missing refund id).
- Added the added_refund_id fix in llm.py. demo.py and the Streamlit app.py now work (the UI listens only on 127.0.0.1).
- Final qwen3:4b run on the final code: 20/20 decisions, 20/20 sections, 0 refunds over Rs 2,000 without approval, 0 duplicates, double-refund test PASS, 17 qwen replies and 3 guardrail replies, 43.5 s per case.
- Wrote requirements.txt, setup.ps1, README.md/html, the report (HTML + PDF) and the viva notes.
