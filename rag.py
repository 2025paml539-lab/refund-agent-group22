"""Agentic RAG over the refund knowledge base (Group 22, Set 4).

Steps: route the question to the right source, keep only the policy that matches
the customer's region and order date, search with BM25, grade the hits,
rewrite a weak query (at most 2 times), and return hits with citations.
If nothing good is found we return found=False and the workflow escalates.
"""
import re
from pathlib import Path

import yaml
from rank_bm25 import BM25Okapi

KB_DIR = Path(__file__).parent / "kb"
MAX_REWRITES = 2
MIN_MATCH_WORDS = 2      # a good hit shares at least 2 query words
MIN_MATCH_SHARE = 0.25   # and at least a quarter of the query words
TOP_K = 3

STOP = set("""a an the i my me we our you your it its is are was were be been to of in on at for and or but
with this that have has had do does did not no can could would should will please hi hello want get got
am so just very don dont what which who about""".split())

# rewrite 1: map customer words to the words the policy uses
SYNONYMS = {
    "broken": "damaged defective", "broke": "damaged defective", "cracked": "damaged",
    "faulty": "defective", "not working": "defective", "stopped working": "defect warranty repair",
    "different item": "wrong item", "never came": "not delivered lost", "never arrived": "not delivered lost",
    "not arrived": "not delivered lost", "didn't arrive": "not delivered lost", "not received": "not delivered lost",
    "missing": "lost not delivered", "late": "transit expected date", "delayed": "transit expected date",
    "changed my mind": "change of mind", "don't like": "change of mind", "dont like": "change of mind",
    "don't want": "change of mind", "no longer need": "change of mind",
    "person": "human agent", "someone": "human agent", "how long": "refund take days",
    "repair": "warranty repair replace", "guarantee": "warranty",
}
# rewrite 2: add the words of the intent the LLM detected
INTENT_TERMS = {
    "damaged": "damaged defective wrong item full refund",
    "change_of_mind": "change of mind return fashion home",
    "not_delivered": "not delivered lost transit expected",
    "warranty": "warranty defect repair replace",
    "human": "human agent person",
    "refund_time": "refund take working days",
}

def _stem(w):
    # very light stemming so damaged/damage and delivered/deliver match
    for suf in ("ing", "ed", "es", "s", "e"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w

# lower-case words without stop words, stemmed, for BM25
def tokens(text):
    words = re.findall(r"[a-z]+", text.lower())
    return [_stem(w) for w in words if len(w) > 1 and w not in STOP]

def load_kb(kb_dir=KB_DIR):
    """Read every markdown file, split it into ## sections, keep the header metadata."""
    chunks = []
    for path in sorted(Path(kb_dir).rglob("*.md")):
        _, front, body = path.read_text(encoding="utf-8").split("---", 2)
        meta = yaml.safe_load(front)
        for part in re.split(r"^## ", body, flags=re.M)[1:]:
            header, _, text = part.partition("\n")
            section_id, _, title = header.strip().partition(" ")
            chunks.append({
                "doc_id": meta["doc_id"], "source": meta["source"], "section_id": section_id,
                "title": title.strip(), "text": text.strip(), "meta": meta,
                "tokens": tokens(title + " " + text),
            })
    return chunks

KB = load_kb()

def policy_for(region, order_date):
    """Return the header of the one policy that applies to this region and order date, or None."""
    for c in KB:
        m = c["meta"]
        if c["source"] == "policy" and m["region"] == region and \
                str(m["effective_from"]) <= str(order_date) <= str(m["effective_to"]):
            return {k: (str(v) if k.startswith("effective") else v) for k, v in m.items()}
    return None

def route(question, intent=None):
    """Pick which sources to search."""
    q = question.lower()
    if intent in ("human", "refund_time") or re.search(r"\b(human|person|someone|agent)\b|how long", q):
        return ["faq"]
    sources = ["policy"]
    if intent == "warranty" or re.search(r"warranty|stopped working|months|repair|guarantee", q):
        sources.append("warranty")
    if re.search(r"headphone|earbud|approval|supervisor", q):
        sources.append("faq")
    return sources

def rewrite(question, attempt, intent=None, llm_rewrite=None):
    """Make a weak query better. Attempt 1 adds synonyms, attempt 2 adds intent words (or asks the LLM)."""
    q = question.lower()
    if attempt == 1:
        extra = [v for k, v in SYNONYMS.items() if k in q]
        return question + (" " + " ".join(extra) if extra else "")
    if intent in INTENT_TERMS:
        return question + " " + INTENT_TERMS[intent]
    if llm_rewrite:
        return llm_rewrite(question)
    return question

# BM25 search in the chosen sources and keep only hits that pass the grade
def _search(query, sources, policy_id):
    q_tok = set(tokens(query))
    hits = []
    for src in sources:
        cands = [c for c in KB if c["source"] == src and (src != "policy" or c["doc_id"] == policy_id)]
        if not cands or not q_tok:
            continue
        scores = BM25Okapi([c["tokens"] for c in cands]).get_scores(list(q_tok))
        for c, s in zip(cands, scores):
            match = len(q_tok & set(c["tokens"]))
            hits.append({"doc_id": c["doc_id"], "source": src, "section_id": c["section_id"],
                         "title": c["title"], "text": c["text"], "score": round(float(s), 3),
                         "match_words": match, "match_share": round(match / len(q_tok), 2)})
    good = [h for h in hits if h["match_words"] >= MIN_MATCH_WORDS and h["match_share"] >= MIN_MATCH_SHARE]
    good.sort(key=lambda h: (h["match_share"], h["score"]), reverse=True)
    return good[:TOP_K]

def retrieve(question, region, order_date, intent=None, llm_rewrite=None):
    """Main entry point used by the workflow."""
    policy = policy_for(region, order_date)
    sources = route(question, intent)
    trace = [f"route -> {sources}", f"policy filter ({region}, {order_date}) -> {policy['doc_id'] if policy else 'none'}"]
    query, tried, hits = question, [], []
    for attempt in range(MAX_REWRITES + 1):
        if attempt:
            query = rewrite(question if attempt == 1 else query, attempt, intent, llm_rewrite)
        tried.append(query)
        hits = _search(query, sources, policy["doc_id"] if policy else None)
        trace.append(f"try {attempt}: '{query}' -> {len(hits)} good hit(s)")
        if hits:
            break
    return {
        "found": bool(hits),
        "hits": hits,
        "citations": [f"[{h['section_id']}] {h['title']} ({h['doc_id']})" for h in hits],
        "policy": policy,
        "queries_tried": tried,
        "trace": trace,
    }
