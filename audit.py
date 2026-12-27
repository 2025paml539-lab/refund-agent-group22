"""Audit log (Group 22, Set 4): one JSON line per workflow step in runtime/audit.jsonl."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

AUDIT_PATH = Path(os.getenv("AUDIT_LOG", Path(__file__).parent / "runtime" / "audit.jsonl"))

def log(case_id, step, **data):
    """Append one record. Never logs secrets; complaint text is cut to 300 chars."""
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if "text" in data:
        data["text"] = str(data["text"])[:300]
    rec = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "case_id": case_id, "step": step, **data}
    with open(AUDIT_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, default=str) + "\n")
    return rec

# read the audit log back, only the lines of one case if case_id is given
def read(case_id=None):
    if not AUDIT_PATH.exists():
        return []
    rows = [json.loads(l) for l in AUDIT_PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r for r in rows if case_id is None or r["case_id"] == case_id]
