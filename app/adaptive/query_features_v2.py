"""Versioned lexical representation for exploratory query-only routers."""

from collections import Counter
from math import log2
import re

import numpy as np
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import StandardScaler

from app.adaptive.query_features import FEATURE_NAMES, TOKEN, PreparedQuery, extract_query_features, preprocess_query

SCHEMA_V2 = "query-only-v2"
EXTRA_NAMES = (
    "content_token_ratio", "long_token_ratio", "token_entropy_bits", "uppercase_token_ratio",
    "mixed_case_token_ratio", "mixed_letter_digit_ratio", "identifier_separator_ratio",
    "path_like_token_ratio", "numeric_token_ratio", "quoted_character_ratio",
)
FEATURE_NAMES_V2 = (*FEATURE_NAMES, *EXTRA_NAMES)
COMMON_TERMS = frozenset("a an the and are as at be by can could did do does for from had has have how "
                         "in into is it of on or should that their this to use was were what when where "
                         "which who why will with would".split())
QUOTED = re.compile(r'["“]([^"“”]+)["”]|‘([^‘’]+)’|\x60([^\x60]+)\x60')
CONFIG = {
    "word": {"ngram_range": (1, 2), "min_df": 2, "max_features": 160, "lowercase": True},
    "character": {"analyzer": "char_wb", "ngram_range": (3, 5), "min_df": 2,
                  "max_features": 240, "lowercase": False},
}


def lexical_features(prepared) -> tuple[float, ...]:
    tokens = prepared.tokens
    n = len(tokens)
    frequencies = Counter(token.casefold() for token in tokens)
    quoted_chars = sum(len(match.group(0)) - 2 for match in QUOTED.finditer(prepared.text))
    return (*extract_query_features(prepared).values,
            sum(token.casefold() not in COMMON_TERMS for token in tokens) / n,
            sum(len(token) >= 9 for token in tokens) / n,
            -sum((count / n) * log2(count / n) for count in frequencies.values()),
            sum(token.isupper() for token in tokens) / n,
            sum(any(c.isupper() for c in token[1:]) and any(c.islower() for c in token) for token in tokens) / n,
            sum(any(c.isalpha() for c in token) and any(c.isdigit() for c in token) for token in tokens) / n,
            sum(any(c in "-_./" for c in token) for token in tokens) / n,
            sum("/" in token or "." in token for token in tokens) / n,
            sum(token.replace(".", "").isdigit() for token in tokens) / n,
            quoted_chars / len(prepared.text))


class QueryRepresentation:
    """Fit all corpus statistics and the numeric scaler only on the supplied fit rows."""

    def __init__(self, profile: str, *, scale: bool = True):
        if profile not in {"v1", "v2_numeric", "v2_tfidf", "retrieval_aware"}:
            raise ValueError("Unknown feature representation")
        self.profile = profile
        self.scaler = StandardScaler() if scale else None
        self.vectorizers = {}

    def parts(self, values):
        if self.profile == "retrieval_aware":
            return np.asarray(values, dtype=float), []
        prepared = [value if isinstance(value, PreparedQuery) else preprocess_query(value) for value in values]
        if self.profile == "v1":
            numeric = [extract_query_features(query).values for query in prepared]
        else:
            numeric = [lexical_features(query) for query in prepared]
        return np.asarray(numeric, dtype=float), [query.text for query in prepared]

    def fit(self, values):
        numeric, text = self.parts(values)
        if self.scaler is not None:
            self.scaler.fit(numeric)
        if self.profile == "v2_tfidf":
            self.vectorizers = {
                "word": TfidfVectorizer(token_pattern=TOKEN.pattern, **CONFIG["word"]).fit(text),
                "character": TfidfVectorizer(**CONFIG["character"]).fit(text),
            }
        return self

    def transform(self, values):
        numeric, text = self.parts(values)
        if self.scaler is not None:
            numeric = self.scaler.transform(numeric)
        if self.vectorizers:
            return hstack([csr_matrix(numeric), *(vectorizer.transform(text)
                                                for vectorizer in self.vectorizers.values())], format="csr")
        return numeric
