"""Configurable defaults for Keywords Explorer calculations."""
from __future__ import annotations

import os

DEFAULT_MARKET = "default"
DEFAULT_LANGUAGE = "en"
CLUSTER_THRESHOLD = float(os.getenv("KEYWORD_CLUSTER_THRESHOLD", "0.42"))
MIN_UNIGRAM_LENGTH = 3
MAX_NGRAM = 3
MAX_PHRASE_WORDS = 6
BODY_TOKEN_LIMIT = 500

DIFFICULTY_WEIGHTS = {
    "page_competition": 0.40,
    "content_strength": 0.25,
    "referring_domains": 0.20,
    "inlinks": 0.15,
}

INTENT_LABELS = ("informational", "navigational", "commercial", "transactional")
SCORE_METHOD_SUGGESTIONS = "internal_ngram_cooccurrence_v1"
SCORE_METHOD_RELATED = "internal_token_cooccurrence_v1"
SCORE_METHOD_DIFFICULTY = "internal_kd_v1"
SCORE_METHOD_INTENT = "rule_based_v1"
SCORE_METHOD_PARENT = "cluster_frequency_v1"
SCORE_METHOD_CLUSTER = "token_similarity_cooccurrence_v1"
SCORE_METHOD_EXTRACT = "weighted_ngram_extraction_v1"
