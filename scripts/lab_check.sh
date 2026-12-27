#!/usr/bin/env bash
# First lab session: record what the BITS VM lab has, so the code can match it.
# Run from the repo folder in ~/workspace:   bash scripts/lab_check.sh
# Output is saved to lab_check.txt -> commit and push it.

OUT=lab_check.txt
{
echo "=== date";            date
echo "=== os";              uname -a; cat /etc/os-release 2>/dev/null | head -3
echo "=== cpu / memory";    nproc; free -h 2>/dev/null | head -2
echo "=== disk ~/workspace"; df -h ~/workspace 2>/dev/null | tail -1
echo "=== gpu";             nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv 2>/dev/null || echo "no nvidia-smi"
echo "=== python";          which python python3; python3 --version
echo "=== packages"
python3 - <<'EOF'
import importlib.metadata as m
for p in ["mcp", "a2a-sdk", "langgraph", "langchain", "langchain-core", "langchain-ollama", "ollama",
          "pydantic", "httpx", "uvicorn", "starlette", "fastapi", "streamlit", "rank-bm25",
          "sentence-transformers", "transformers", "torch", "crewai", "google-adk", "openai-agents", "pyyaml"]:
    try:
        print(f"{p:24s} {m.version(p)}")
    except m.PackageNotFoundError:
        print(f"{p:24s} NOT INSTALLED")
EOF
echo "=== ollama";          which ollama; ollama --version 2>&1; ollama list 2>&1
echo "=== ollama server";   curl -s -m 5 http://localhost:11434/api/tags | head -c 600; echo
echo "=== internet (pypi, github, ollama registry)"
for u in https://pypi.org/simple/a2a-sdk/ https://github.com https://registry.ollama.ai; do
  printf "%-40s " "$u"; curl -s -o /dev/null -m 8 -w "%{http_code}\n" "$u" || echo fail
done
echo "=== pip install allowed?"; python3 -m pip --version
} 2>&1 | tee "$OUT"
echo
echo "Saved to $OUT. Now run:  git add $OUT && git commit -m 'lab check' && git push"
