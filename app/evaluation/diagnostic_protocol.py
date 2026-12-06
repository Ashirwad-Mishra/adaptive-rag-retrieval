"""Pure selection and execution-order rules for the frozen diagnostic study."""

from random import Random

STRATA = ("provisional_unanswerable", "cross_document", "within_document_multi_passage",
          "initial_coverage_failure", "straightforward_answerable")
SYSTEM_ORDER = (0, 1, 7, 2, 6, 3, 5, 4)


def diagnostic_stratum(answerability, source_count, complete_coverage):
    if answerability == "unanswerable":
        return STRATA[0]
    if answerability == "multiple_documents" and source_count >= 2:
        return STRATA[1]
    if answerability == "multiple_passages" and source_count == 1:
        return STRATA[2]
    if answerability == "single_passage" and len(complete_coverage) == 3:
        return STRATA[4] if all(complete_coverage) else STRATA[3]
    return None


def balanced_jobs(questions, systems, seed):
    """Interleave fixed Williams orders over the selected question blocks."""
    if len(systems) != 8 or len(set(systems)) != 8 or len(set(questions)) != len(questions) or len(questions) > 10:
        raise ValueError("Expected up to ten unique questions and eight distinct systems.")
    rng = Random(seed)
    ordered = sorted(questions)
    rng.shuffle(ordered)
    offsets = list(range(8))
    rng.shuffle(offsets)
    offsets.extend((offsets[0], (offsets[0] + 4) % 8))
    for wave, position in enumerate(SYSTEM_ORDER, 1):
        wave_questions = list(zip(ordered, offsets[:len(ordered)], strict=True))
        rng.shuffle(wave_questions)
        for question_id, offset in wave_questions:
            yield {"wave": wave, "question_id": question_id, "system": systems[(position + offset) % 8]}


def semantic_key(question_version, exact_answer, citations, context_sha256):
    """Full-semantic identity only. Preserve the answer and citation ordering."""
    return question_version, exact_answer, tuple(citations), context_sha256
