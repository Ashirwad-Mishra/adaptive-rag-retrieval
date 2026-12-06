"""Deterministic, evidence-connected splitting for two evaluation protocols."""

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import asdict
from difflib import SequenceMatcher
from itertools import combinations
from math import isclose, isfinite
from random import Random

from app.benchmark_data.identifiers import fingerprint
from app.benchmark_data.schema import ChunkRecord, Protocol, QuestionRecord

SPLITS = ("train", "validation", "test")
DEFAULT_RATIOS = {"train": 0.6, "validation": 0.2, "test": 0.2}
NEAR_THRESHOLD = 0.88
MIN_NEAR_TOKENS = 5


def normalized_question(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.findall(r"[^\W_]+", text))


def near_duplicate_pairs(
    questions: list[QuestionRecord], threshold: float = NEAR_THRESHOLD
) -> list[tuple[str, str, float]]:
    normalized = sorted((row.question_id, normalized_question(row.question))
                        for row in questions)
    pairs = []
    for (left, a), (right, b) in combinations(normalized, 2):
        a_tokens, b_tokens = a.split(), b.split()
        shortest = min(len(a_tokens), len(b_tokens))
        if a == b or shortest < MIN_NEAR_TOKENS:
            continue
        longest = max(len(a_tokens), len(b_tokens))
        if 2 * shortest / (shortest + longest) < threshold:
            continue
        similarity = SequenceMatcher(None, a_tokens, b_tokens, autojunk=False).ratio()
        if similarity >= threshold:
            pairs.append((left, right, similarity))
    return pairs


def question_documents(question: QuestionRecord) -> set[str]:
    documents = set(question.source_document_ids)
    for group in question.gold_evidence_groups:
        documents.update(item.document_id for item in group.items)
    return documents


def connected_questions(
    questions: list[QuestionRecord], chunks: list[ChunkRecord], protocol: Protocol,
    near_pairs: list[tuple[str, str, float]] | None = None,
) -> tuple[list[list[str]], dict[str, int]]:
    """Return connected components under all applicable leakage relations."""
    if protocol not in ("fixed_corpus", "unseen_document"):
        raise ValueError(f"Unknown split protocol {protocol!r}")
    ids = sorted(row.question_id for row in questions)
    parents = {question_id: question_id for question_id in ids}
    if len(parents) != len(ids):
        raise ValueError("Question IDs must be unique before splitting")

    def root(question_id: str) -> str:
        while parents[question_id] != question_id:
            parents[question_id] = parents[parents[question_id]]
            question_id = parents[question_id]
        return question_id

    links = Counter()

    def connect(left: str, right: str, rule: str) -> None:
        if left == right:
            return
        links[rule] += 1
        a, b = sorted((root(left), root(right)))
        parents[b] = a

    keyed = {}
    positions = defaultdict(set)
    by_chunk = {chunk.chunk_id: chunk for chunk in chunks}

    def connect_key(question_id: str, rule: str, key: object) -> None:
        if key:
            previous = keyed.setdefault((rule, key), question_id)
            connect(previous, question_id, rule)

    for row in sorted(questions, key=lambda record: record.question_id):
        question_id = row.question_id
        connect_key(question_id, "family", row.family_id)
        connect_key(question_id, "exact_question", normalized_question(row.question))
        if protocol == "unseen_document":
            if not row.source_document_ids:
                raise ValueError(f"{question_id} requires source documents for this protocol")
            for document in sorted(question_documents(row)):
                connect_key(question_id, "source_document", document)
        for group in row.gold_evidence_groups:
            evidence_locations = tuple(sorted({
                (item.document_id, item.page_number, item.start, item.end)
                for item in group.items
            }))
            connect_key(question_id, "evidence_group", evidence_locations)
            for item in group.items:
                connect_key(question_id, "evidence_chunk", item.chunk_id)
                chunk = by_chunk.get(item.chunk_id)
                if chunk is not None:
                    connect_key(question_id, "identical_chunk_text", chunk.text_sha256)
                start, end = ((chunk.start, chunk.end) if chunk else
                              (item.start, item.end))
                positions[item.document_id, item.page_number].add(
                    (start, end, question_id)
                )

    for spans in positions.values():
        active = []
        for start, end, question_id in sorted(spans):
            active = [(finish, other) for finish, other in active if finish > start]
            for other in sorted({other for _, other in active}):
                connect(question_id, other, "overlapping_passages")
            active.append((end, question_id))
    if near_pairs is None:
        near_pairs = near_duplicate_pairs(questions)
    for left, right, _ in near_pairs:
        connect(left, right, "near_duplicate_question")

    groups = defaultdict(list)
    for question_id in ids:
        groups[root(question_id)].append(question_id)
    return list(groups.values()), dict(sorted(links.items()))


def split_fingerprint(questions: list[QuestionRecord]) -> str:
    payload = []
    for row in sorted(questions, key=lambda item: item.question_id):
        record = asdict(row)
        del record["split"]
        payload.append(record)
    return fingerprint(payload)


def plan_split(
    questions: list[QuestionRecord], chunks: list[ChunkRecord], protocol: Protocol,
    *, seed: int = 42, ratios: dict[str, float] | None = None,
) -> dict:
    """Assign whole components by minimizing size/category/difficulty deviations."""
    ratios = DEFAULT_RATIOS.copy() if ratios is None else dict(ratios)
    if (set(ratios) != set(SPLITS)
            or any(not isfinite(value) or value < 0 for value in ratios.values())
            or not isclose(sum(ratios.values()), 1.0, abs_tol=1e-9)):
        raise ValueError("Split ratios must be nonnegative and sum to one")
    groups, link_counts = connected_questions(questions, chunks, protocol)
    indexed = {row.question_id: row for row in questions}

    def features(ids: list[str]) -> Counter:
        profile = Counter({("overall", ""): len(ids)})
        for question_id in ids:
            row = indexed[question_id]
            profile["category", row.category] += 1
            profile["difficulty", row.difficulty] += 1
        return profile

    total = features(sorted(indexed))
    rng = Random(seed)
    rng.shuffle(groups)
    groups.sort(key=len, reverse=True)
    eligible = [split for split in SPLITS if ratios[split] > 0]
    rng.shuffle(eligible)
    allocations = {split: [] for split in SPLITS}
    counts = {split: Counter() for split in SPLITS}
    group_manifest = []
    for ids in groups:
        profile = features(ids)

        def cost(split: str) -> float:
            delta = 0.0
            for key, added in profile.items():
                target = total[key] * ratios[split]
                current = counts[split][key] - target
                weight = 2 if key[0] == "overall" else 1
                delta += weight * ((current + added) ** 2 - current ** 2) / total[key]
            return delta

        selected = min(eligible, key=cost)
        allocations[selected].extend(ids)
        counts[selected].update(profile)
        group_manifest.append({"split": selected, "question_ids": ids})

    split_report = {}
    for name in SPLITS:
        ids = sorted(allocations[name])
        target = ratios[name] * len(questions)
        rows = [indexed[question_id] for question_id in ids]
        split_report[name] = {
            "question_ids": ids, "actual_count": len(ids), "target_count": target,
            "count_delta": len(ids) - target,
            "actual_ratio": len(ids) / len(questions) if questions else 0.0,
            "category_counts": dict(sorted(Counter(row.category for row in rows).items())),
            "difficulty_counts": dict(sorted(Counter(row.difficulty for row in rows).items())),
            "document_counts": dict(sorted(Counter(
                doc for row in rows for doc in question_documents(row)
            ).items())),
        }
    return {
        "protocol": protocol, "seed": seed, "target_ratios": ratios,
        "question_sha256": split_fingerprint(questions), "question_count": len(questions),
        "near_duplicate_threshold": NEAR_THRESHOLD,
        "component_count": len(groups), "largest_component": max(map(len, groups), default=0),
        "link_counts": link_counts, "components": group_manifest, "splits": split_report,
    }
