"""Separate artifact-derived citation checks from source-bound semantic judgments."""

from dataclasses import dataclass

MODES = ("human", "model_assisted", "synthetic_fixture")
SEMANTIC_LABELS = ("entailed", "unsupported", "contradicted", "uncertain")


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


@dataclass(frozen=True)
class Judgment:
    answer_judgment_key: str
    question_version: str
    payload_sha256: str
    mode: str
    judge_id: str
    reference_fact_ids: tuple[str, ...]
    supported_fact_ids: tuple[str, ...]
    claim_results: tuple[str, ...]
    correct: bool | None
    answerable: bool | None


def score_answer(row: dict, judgment: Judgment | None = None) -> dict:
    status = row["response"]["status"]
    answered = status in {"answered", "partially_answered"}
    abstained = status == "abstained"
    citations = row.get("candidate_citation_audit") or {}
    deterministic = {"answered": answered, "abstained": abstained, "generation_error": status == "generation_error",
                     "citation_validity": ratio(citations.get("valid"), citations.get("total")),
                     "syntactic_citation_completeness": ratio(citations.get("claims_with_citation"), citations.get("claims"))}
    if judgment is None:
        return {"deterministic": deterministic, "semantic": None}
    if (judgment.mode not in MODES or not judgment.judge_id.strip()
            or (judgment.answer_judgment_key, judgment.question_version, judgment.payload_sha256)
            != (row["answer_judgment_key"], row["question_version"], row["supplied_payload_sha256"])):
        raise ValueError("The assessment provenance or exact answer/evidence version differs")
    if (len(judgment.claim_results) != len(row["response"]["claims"])
            or not set(judgment.claim_results) <= set(SEMANTIC_LABELS)
            or not set(judgment.supported_fact_ids) <= set(judgment.reference_fact_ids)
            or (not answered and (judgment.correct is not None or judgment.supported_fact_ids))):
        raise ValueError("The judgment does not cover the exact claims or reference facts")
    if any(flag is not None and type(flag) is not bool for flag in (judgment.correct, judgment.answerable)):
        raise ValueError("Invalid human/model semantic label")
    claims = judgment.claim_results
    judged = [label for label in claims if label != "uncertain"]
    entailed = claims.count("entailed")
    return {"deterministic": deterministic,
            "semantic": {"provenance": judgment.mode, "judge_id": judgment.judge_id,
                         "answer_correct": judgment.correct, "answerable": judgment.answerable,
                         "reference_completeness": ratio(len(set(judgment.supported_fact_ids)),
                                                         len(set(judgment.reference_fact_ids))),
                         "citation_entailment": ratio(entailed, len(judged)),
                         "semantic_citation_completeness": ratio(entailed, len(claims)),
                         "unsupported_claims": claims.count("unsupported"),
                         "contradictions": claims.count("contradicted"),
                         "unresolved_claim_judgments": claims.count("uncertain"),
                         "abstention_correct": (answered if judgment.answerable else abstained)
                         if judgment.answerable is not None else None}}


def population_semantics(rows: list[dict], *, mode: str, judge_id: str) -> dict:
    if mode not in MODES or not judge_id.strip():
        raise ValueError("Declare one judge and provenance for each aggregate")
    joined = [(row["deterministic"], row["semantic"]) for row in rows if row["semantic"] is not None
              and (row["semantic"]["provenance"], row["semantic"]["judge_id"]) == (mode, judge_id)]
    answerable = [base for base, semantic in joined if semantic["answerable"] is True]
    selected = [semantic for base, semantic in joined if base["answered"] and semantic["answer_correct"] is not None]
    known = [semantic["abstention_correct"] for _, semantic in joined if semantic["abstention_correct"] is not None]
    return {"mode": mode, "judge_id": judge_id, "judged_outcomes": len(joined), "answerable_n": len(answerable),
            "answerable_coverage": ratio(sum(base["answered"] for base in answerable), len(answerable)),
            "selected_correctness_n": len(selected),
            "selective_answer_accuracy": ratio(sum(result["answer_correct"] for result in selected), len(selected)),
            "abstention_accuracy_n": len(known), "abstention_accuracy": ratio(sum(known), len(known))}
