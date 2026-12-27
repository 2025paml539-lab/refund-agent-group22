"""Build the submission ZIP with one top folder (like Assignment 1) and check it for local paths / tokens.
Usage: python scripts/make_zip.py
"""
import re, zipfile
from pathlib import Path
TOP = "Group22_Assignment_2_set_4"
# files and folders that go into the submission (no .venv, no runtime, no plan / worklog / viva notes)
keep = sorted([p for p in Path(".").glob("*.py")] + [Path(p) for p in ["cases.json", "README.md", "README.html",
        "requirements.txt", "setup.ps1", "TEST_RESULTS.json", "Group22_Project_Report.pdf", "Group22_Project_Report.html"]])
for d in ["data", "kb", "tests", "scripts", "evidence"]:
    keep += sorted(p for p in Path(d).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
# laptop paths or the remote-desktop token must never be inside (lab /home paths in evidence logs are fine)
bad = [str(p) for p in keep if p.suffix not in (".png", ".pdf")
       and re.search(r"/Users/|token=", p.read_text(encoding="utf-8", errors="ignore"))]
print("files with laptop paths or tokens:", bad or "none")
with zipfile.ZipFile(TOP + ".zip", "w", zipfile.ZIP_DEFLATED) as z:
    for p in keep:
        z.write(p, f"{TOP}/{p}")
print(len(keep), "files ->", TOP + ".zip", round(Path(TOP + ".zip").stat().st_size / 1024), "KB")
