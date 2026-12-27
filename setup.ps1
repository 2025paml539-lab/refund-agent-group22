# setup.ps1 - Windows setup for our refund agent (Group 22, Set 4)
# I tested the code in the BITS lab (Ubuntu, Python 3.12). On Windows use Python 3.12+ and Ollama.
# Run from the project folder:  powershell -ExecutionPolicy Bypass -File setup.ps1

# 1. make a virtual environment and install the pinned packages
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt

# 2. download the local LLM we used (needs Ollama from https://ollama.com)
ollama pull qwen3:4b

# 3. quick check with the keyword LLM (no Ollama needed, runs in seconds)
$env:TODAY = "2026-12-27"
.\.venv\Scripts\python demo.py --fake

# 4. what to run next
Write-Host "Full 20-case evaluation : .\.venv\Scripts\python evaluate.py"
Write-Host "Demo with qwen3         : .\.venv\Scripts\python demo.py"
Write-Host "Streamlit UI            : .\.venv\Scripts\streamlit run app.py --server.address 127.0.0.1"
