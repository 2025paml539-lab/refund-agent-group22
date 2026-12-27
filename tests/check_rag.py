"""Check the agentic RAG: right section, right region/date policy, rewrite loop, and 'not found'."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rag

# (question, region, order_date, expected section or None for not found)
CASES = [
    ("my headphones arrived broken", "north", "2026-12-15", "POL-NORTH-V2-1"),
    ("my headphones arrived broken", "north", "2026-11-25", "POL-NORTH-V1-1"),
    ("I changed my mind about the bedsheet, I don't like the colour", "south", "2026-12-10", "POL-SOUTH-V1-2"),
    ("my parcel never came", "north", "2026-12-20", "POL-NORTH-V2-3"),
    ("my order is late and still not here", "south", "2026-12-20", "POL-SOUTH-V1-3"),
    ("the mixer stopped working after 7 months", "north", "2026-05-02", "WAR-2"),
    ("can I talk to a person please", "north", "2026-12-15", "FAQ-2"),
    ("what is the capital of France", "north", "2026-12-15", None),
]

passed = 0
for q, region, date, want in CASES:
    r = rag.retrieve(q, region, date)
    got = [h["section_id"] for h in r["hits"]]
    # every policy hit must come from the one policy for this region and date
    wrong_policy = [h for h in r["hits"] if h["source"] == "policy" and h["doc_id"] != r["policy"]["doc_id"]]
    ok = (not r["found"]) if want is None else (want in got)
    ok = ok and not wrong_policy
    passed += ok
    print(f"{'PASS' if ok else 'FAIL'} | {q} | {region} {date}")
    print(f"      policy={r['policy']['doc_id'] if r['policy'] else None} found={r['found']} hits={got} tries={len(r['queries_tried'])}")
    for c in r["citations"]:
        print(f"      cite {c}")
print(f"\n{passed}/{len(CASES)} RAG checks passed")
sys.exit(0 if passed == len(CASES) else 1)
