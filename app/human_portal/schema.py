"""Review unit and judgment vocabularies shared by the portal and export adapter."""

import hashlib
import json
import re

UNCERTAIN = "uncertain"
ELIGIBILITIES = ("pending", "non_expert", "expert")
DIMENSIONS = {
    "clarity": ("Is the question clear enough to understand what it asks?", ("clear", "unclear")),
    "direct_support": ("Do the passages directly support the requested information?", ("yes", "partly", "no")),
    "sufficiency": ("Do the passages contain enough information to answer all parts?", ("sufficient", "partial", "insufficient")),
    "contradiction": ("Do the passages disagree about something needed for the question?", ("yes", "no")),
    "entailment": ("Do the cited passages support the statements they are cited for?", ("all", "some", "none")),
    "completeness": ("Does the answer address all parts supported by the passages?", ("complete", "partial", "incomplete")),
    "answer_clarity": ("Is the answer clear and understandable?", ("clear", "partly", "unclear")),
    "unsupported_claims": ("Does the answer contain unsupported or contradictory information?", ("yes", "no")),
    "abstention": ("Given the passages, was it appropriate to decline an answer?", ("appropriate", "inappropriate", "not_applicable")),
    "technical": ("Is the answer technically correct?", ("correct", "partly_correct", "incorrect", "not_applicable")),
    "corpus_answerability": ("What answerability status can you verify across the corpus?", ("answerable", "unanswerable", "unverified")),
    "disposition": ("What expert disposition applies to this item?", ("accept", "revise", "exclude")),
}
STUDENT_DIMENSIONS = frozenset(DIMENSIONS) - {"technical", "corpus_answerability", "disposition"}
KINDS = {
    "benchmark": ("clarity", "direct_support"),
    "calibration": ("clarity", "direct_support"),
    "sufficiency": ("sufficiency", "contradiction"),
    "dense": ("direct_support", "sufficiency"),
    "answer": ("entailment", "completeness", "abstention"),
    "assessment": ("sufficiency", "contradiction"),
}
LABELS = {
    "clear": "Clear", "unclear": "Unclear", "yes": "Yes", "partly": "Partly", "no": "No",
    "sufficient": "Enough information", "partial": "Some parts only", "insufficient": "Not enough information",
    "all": "All statements", "some": "Some statements", "none": "None of the statements",
    "complete": "Complete", "incomplete": "Incomplete", "appropriate": "Appropriate",
    "inappropriate": "Inappropriate", "not_applicable": "Not applicable", "uncertain": "I'm unsure",
}


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(json_text(value).encode("utf-8")).hexdigest()


def plain(value, maximum, name, optional=False):
    if not isinstance(value, str) or len(value) > maximum or (not optional and not value.strip()):
        raise ValueError(f"Invalid {name}.")
    return value


def hash_value(value, name):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{64}", value):
        raise ValueError(f"Invalid {name}.")
    return value


def dimensions(content, kind):
    result = list(KINDS[kind])
    if not content["evidence"] and kind in {"benchmark", "calibration"}:
        result.remove("direct_support")
    return result


def checked_judgments(values, required, partial=False):
    if not isinstance(values, dict) or not set(values) <= set(required):
        raise ValueError("Unexpected evaluation answers.")
    if not partial and set(values) != set(required):
        raise ValueError("Choose an answer or the uncertainty option for every item.")
    for key, value in values.items():
        if not isinstance(value, str) or value not in (*DIMENSIONS[key][1], UNCERTAIN):
            raise ValueError("Invalid evaluation choice.")
    return values


def display_dimensions(names):
    return [{"id": name, "prompt": DIMENSIONS[name][0],
             "choices": [{"value": item, "label": LABELS.get(item, item.replace("_", " ").capitalize())}
                         for item in (*DIMENSIONS[name][1], UNCERTAIN)]} for name in names]
