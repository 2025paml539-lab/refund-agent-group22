"""Build the project report: fill the case table from TEST_RESULTS.json and write the HTML.
Usage: python scripts/make_report.py   (then Chrome prints the HTML to PDF)
"""
import json, sys
from pathlib import Path
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
from md2html import convert, CSS   # our small markdown converter

COVER = """<div class="cover">
<h1>Customer Support Refund Resolution Agent</h1>
<p>PCAM ZG519 Agentic AI - Assignment 2, Set 4, Problem 4</p>
<p><b>Group 22</b></p>
<table class="c"><tr><th>Name</th><th>BITS ID</th></tr>
<tr><td>Nandhaluru Kishore</td><td>2025paml539</td></tr>
<tr><td>Satya Prakash</td><td>2025paml561</td></tr>
<tr><td>Takkars Bhavani</td><td>2025paml562</td></tr></table>
<p>GitHub: <a href="https://github.com/2025paml539-lab/refund-agent-group22">https://github.com/2025paml539-lab/refund-agent-group22</a></p>
<p>December 2026</p></div>
<div style="page-break-after:always"></div>"""

def case_table():
    """One markdown table row per test case: what we expected and what the agent did."""
    res = json.loads((BASE / "TEST_RESULTS.json").read_text())
    rows = ["| Case | Type | Complaint | Expected | Got | Section | OK |", "|---|---|---|---|---|---|---|"]
    for c in res["cases"]:
        text = c["text"] if len(c["text"]) <= 60 else c["text"][:57] + "..."
        rows.append(f"| {c['id']} | {c['category']} | {text.replace('|', '/')} | {c['expected']} | "
                    f"{c['outcome']} | {c.get('section') or '-'} | {'yes' if c['match'] else 'NO'} |")
    return "\n".join(rows)

if __name__ == "__main__":
    # put the case table into the report text, convert it, and add the cover page on top
    md = (BASE / "REPORT.md").read_text(encoding="utf-8").replace("{{CASE_TABLE}}", case_table())
    css = CSS + ".cover{text-align:center;margin-top:120px}.cover table.c{margin:20px auto}"
    page = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Group 22 - Refund agent report</title>"
            f"<style>{css}</style></head><body>\n{COVER}\n{convert(md)}\n</body></html>\n")
    (BASE / "Group22_Project_Report.html").write_text(page, encoding="utf-8")
    print("wrote Group22_Project_Report.html")
