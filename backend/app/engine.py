"""Rule-based classification and knowledge matching.

This stands in for the Copilot Studio agent. To use an LLM later, replace
find_article() and classify() and keep their return shapes.
"""
import json
import re
from pathlib import Path

ARTICLES = json.loads((Path(__file__).parent / "knowledge.json").read_text(encoding="utf-8"))
BY_ID = {a["id"]: a for a in ARTICLES}


def _has(text: str, phrase: str) -> bool:
    return re.search(rf"\b{re.escape(phrase)}\b", text) is not None


def find_article(text: str):
    """Best article by matched phrases (longer phrases weigh more), or None."""
    text = " ".join(text.lower().replace("-", " ").split())
    best, best_score = None, 0
    for article in ARTICLES:
        score = sum(len(p.split()) for p in article["phrases"] if _has(text, p))
        if score > best_score:
            best, best_score = article, score
    return best


def classify(text: str) -> str:
    """Priority from service and business impact, per the project guide."""
    t = text.lower()

    def any_of(*patterns):
        return any(re.search(p, t) for p in patterns)

    wide = any_of(r"\beveryone\b", r"\ball (of )?(our )?(users|staff|employees)\b", r"\bentire\b",
                  r"\bwhole (company|organi[sz]ation|team|office)\b", r"\bsubscription\b", r"\bproduction\b")
    down = any_of(r"\boutage\b", r"\bis down\b", r"\bare down\b", r"\bunavailable\b", r"\bdisabled\b",
                  r"\b(cannot|can't|unable to) (access|sign in|log ?in|connect|work)\b", r"\bnot working\b")
    workaround = any_of(r"\bworkaround\b(?! (is )?not)", r"\balternative\b", r"\bstill (works|able)\b") \
        and not any_of(r"\bno (workaround|alternative)\b")
    several = wide or any_of(r"\b(multiple|several|many) (users|people|staff)\b")

    if wide and down and not workaround:
        return "P1"
    if several and (down or any_of(r"\bslow\b", r"\bdegraded\b", r"\bfailing\b")):
        return "P2"
    if any_of(r"\bhow (do|can|to)\b", r"\bdocumentation\b", r"\bclarif", r"\bwhat is\b") and not down:
        return "P4"
    return "P3"
