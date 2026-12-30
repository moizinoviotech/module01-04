"""Search intent classification from keyword structure and matching page context."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from modules.module_01_keyword_research.keywords_explorer.constants import SCORE_METHOD_INTENT
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    normalize_keyword,
    phrase_matches,
    tokenize,
)

# Linguistic / commercial markers, not topic keywords. Any seed can match these
# patterns; unknown phrases fall through to a default informational label.
TRANSACTIONAL_PATTERNS = (
    r"\bbuy\b", r"\bpurchase\b", r"\border\b", r"\bcoupon\b", r"\bdiscount\b",
    r"\bdeal\b", r"\bcheap\b", r"\bprice\b", r"\bfor sale\b", r"\bdownload\b",
    r"\bsign ?up\b", r"\bsubscribe\b", r"\bcheckout\b", r"\bshipping\b",
    r"\bcart\b", r"\bpromo\b",
)
COMMERCIAL_PATTERNS = (
    r"\bbest\b", r"\breview\b", r"\breviews\b", r"\bvs\b", r"\bversus\b",
    r"\bcompare\b", r"\bcomparison\b", r"\btop\b", r"\balternative\b",
    r"\balternatives\b", r"\brating\b", r"\bvs.\b",
)
NAVIGATIONAL_PATTERNS = (
    r"\blogin\b", r"\bsign in\b", r"\bofficial\b", r"\bwebsite\b",
    r"\bhomepage\b", r"\bportal\b", r"\baccount\b", r"\bdashboard\b",
)
INFORMATIONAL_PATTERNS = (
    r"\bhow\b", r"\bwhat\b", r"\bwhy\b", r"\bwhen\b", r"\bwhere\b",
    r"\bguide\b", r"\btutorial\b", r"\btips\b", r"\bmeaning\b",
    r"\bdefinition\b", r"\bexamples?\b", r"\bideas\b", r"\bvs\b",
)
QUESTION_PREFIXES = ("how", "what", "why", "when", "where", "who", "which")


def _match_count(text: str, patterns: tuple[str, ...]) -> int:
    return sum(1 for pattern in patterns if re.search(pattern, text))


def _intent_scores(text: str) -> dict[str, int]:
    return {
        "transactional": _match_count(text, TRANSACTIONAL_PATTERNS),
        "commercial": _match_count(text, COMMERCIAL_PATTERNS),
        "navigational": _match_count(text, NAVIGATIONAL_PATTERNS),
        "informational": _match_count(text, INFORMATIONAL_PATTERNS),
    }


def _relevant_page_snippets(keyword: str, page_texts: list[str] | None) -> list[str]:
    snippets: list[str] = []
    for raw in page_texts or []:
        snippet = normalize_keyword(raw)[:240]
        if not snippet:
            continue
        if phrase_matches(keyword, snippet) or all(token in tokenize(snippet) for token in tokenize(keyword)):
            snippets.append(snippet)
        if len(snippets) >= 3:
            break
    return snippets


def classify_intent(
    keyword: str,
    page_texts: list[str] | None = None,
) -> dict[str, Any]:
    """Classify any keyword using phrase structure plus matching page context."""
    text = normalize_keyword(keyword)
    scores = _intent_scores(text)
    tokens = tokenize(text)
    reasons: list[str] = []
    if tokens and tokens[0] in QUESTION_PREFIXES:
        scores["informational"] += 2
        reasons.append("question_structure")
    if " vs " in f" {text} " or " versus " in f" {text} ":
        scores["commercial"] += 2
        reasons.append("comparison_structure")
    page_snippets = _relevant_page_snippets(text, page_texts)
    source = "keyword"
    if page_snippets:
        page_scores = _intent_scores(" ".join(page_snippets))
        if sum(scores.values()) <= 0 and sum(page_scores.values()) > 0:
            for label, value in page_scores.items():
                scores[label] += value
            source = "keyword_and_matching_pages"
            reasons.append("matching_page_titles")
        elif sum(page_scores.values()) > 0:
            for label, value in page_scores.items():
                scores[label] += value
            source = "keyword_and_matching_pages"
            reasons.append("matching_page_titles")
    intent = max(scores, key=lambda label: (scores[label], label == "informational"))
    top = scores[intent]
    if top <= 0:
        intent = "informational"
        confidence = 0.35
        reasons.append("no_commercial_or_transactional_markers")
        explanation = (
            "No transactional, commercial, or navigational markers were found, "
            "so the phrase is treated as informational research intent."
        )
    else:
        total = sum(scores.values()) or 1
        confidence = round(min(0.95, 0.45 + (top / total) * 0.5), 2)
        if source != "keyword":
            confidence = round(min(confidence, 0.8), 2)
        explanation = f"Classified as {intent} from {source.replace('_', ' ')} signals."
    return {
        "intent": intent,
        "confidence": confidence,
        "method": SCORE_METHOD_INTENT,
        "method_label": "internally_calculated_rule_based",
        "disclaimer": "This is an internal rule-based classification, not a Google intent label.",
        "calculated_at": datetime.now(timezone.utc).isoformat(),
        "signals": scores,
        "signal_source": source,
        "reasons": reasons,
        "explanation": explanation,
    }


async def search_intent(**kwargs: Any) -> dict[str, Any]:
    """Compatibility wrapper used by the existing feature module name."""
    return classify_intent(
        str(kwargs.get("keyword") or ""),
        list(kwargs.get("page_texts") or []),
    )
