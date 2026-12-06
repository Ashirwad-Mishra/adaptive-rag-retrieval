"""Stable, query-text-only features shared by future training and inference."""

import re
import unicodedata
from dataclasses import dataclass

FEATURE_SCHEMA = "query-only-v1"
FEATURE_NAMES = (
    "character_count", "token_count", "unique_token_count", "unique_token_ratio",
    "mean_token_length", "wh_opening", "starts_what_which", "starts_who_where_when",
    "starts_why", "starts_how", "numeric_expression_count", "measurement_indicator",
    "comparison_indicator", "definition_indicator", "causal_indicator",
    "procedural_indicator", "technical_token_count", "acronym_count",
    "max_acronym_length", "quoted_span_count", "question_mark_count",
    "punctuation_count", "compositional_marker_count",
)
TOKEN = re.compile(r"[^\W_]+(?:[-_./][^\W_]+)*")
NUMERIC = re.compile(r"(?<!\w)[+-]?\d+(?:[.,:/]\d+)*%?(?!\w)")
MEASUREMENT = re.compile(
    r"\d(?:\s*(?:%|°[cf]|ms|µs|μs|ns|kb|mb|gb|db|hz|km|mhz|ghz|kwh|watts?)\b|\s*%)",
    re.IGNORECASE,
)
ACRONYM = re.compile(r"(?<!\w)[A-Z][A-Z0-9]{1,}(?!\w)")
QUOTES = re.compile(r"""["“][^"“”\n]+["”]|‘[^‘’\n]+’|(?<!\w)'[^'\n]+'(?!\w)|\x60[^\x60\n]+\x60""")
COMPARISON = re.compile(
    r"\b(?:compare|compared|comparison|versus|vs|differ|differs|difference|trade-offs?|"
    r"rather than|similarities|contrast|better than|worse than)\b",
)
DEFINITION = re.compile(
    r"(?:^what (?:is|are|does)\b|\b(?:define|definition|refers? to|mean(?:ing)? of|mean by)\b)",
)
CAUSAL = re.compile(r"\b(?:why|because|cause[sd]?|leads? to|due to|as a result|effect of)\b")
PROCEDURAL = re.compile(
    r"(?:^how (?:can|do|does|did|would|should|to)\b|\b(?:steps?|procedure|workflow|configure)\b)",
)
COMPOSITION = re.compile(r"\b(?:and|both|respectively|then|if|given|combine|across|while|assuming)\b")


@dataclass(frozen=True)
class PreparedQuery:
    text: str
    tokens: tuple[str, ...]


@dataclass(frozen=True)
class QueryFeatures:
    values: tuple[float, ...]
    schema: str = FEATURE_SCHEMA

    def as_mapping(self) -> dict[str, float]:
        return dict(zip(FEATURE_NAMES, self.values, strict=True))


def preprocess_query(query: str) -> PreparedQuery:
    """Normalize Unicode and whitespace while retaining casing and punctuation."""
    if not isinstance(query, str):
        raise TypeError("Query must be a string")
    normalized = unicodedata.normalize("NFKC", query)
    if any(unicodedata.category(char) in {"Cc", "Cs"} and not char.isspace() for char in normalized):
        raise ValueError("Query contains a non-whitespace control character")
    text = " ".join(normalized.split())
    tokens = tuple(TOKEN.findall(text))
    if not tokens:
        raise ValueError("Query must contain at least one word or number")
    return PreparedQuery(text, tokens)


def extract_query_features(query: str | PreparedQuery) -> QueryFeatures:
    """Accept only query text or its preprocessing result. No corpus or labels are used."""
    prepared = query if isinstance(query, PreparedQuery) else preprocess_query(query)
    text, tokens = prepared.text, prepared.tokens
    if not text or not tokens:
        raise ValueError("Prepared query must contain at least one word or number")
    lower = text.casefold()
    head = tokens[0].casefold()
    unique = len({token.casefold() for token in tokens})
    acronym_lengths = [len(token) for token in ACRONYM.findall(text)]
    technical = sum(
        any(char.isalpha() for char in token)
        and (any(mark in token for mark in "-_./") or any(char.isdigit() for char in token))
        for token in tokens
    )
    values = (
        len(text), len(tokens), unique, unique / len(tokens),
        sum(map(len, tokens)) / len(tokens),
        head in {"what", "which", "who", "where", "when", "why", "how", "whose", "whom"},
        head in {"what", "which"}, head in {"who", "where", "when"},
        head == "why", head == "how", len(NUMERIC.findall(text)),
        bool(MEASUREMENT.search(text)), bool(COMPARISON.search(lower)),
        bool(DEFINITION.search(lower)), bool(CAUSAL.search(lower)), bool(PROCEDURAL.search(lower)),
        technical, len(acronym_lengths), max(acronym_lengths, default=0), len(QUOTES.findall(text)),
        text.count("?"), sum(unicodedata.category(char).startswith("P") for char in text),
        len(COMPOSITION.findall(lower)),
    )
    return QueryFeatures(tuple(map(float, values)))
