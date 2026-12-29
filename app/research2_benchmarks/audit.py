"""Aggregate-only audit of official partitions without retrieval or model selection."""

from collections import Counter
from itertools import combinations
import json
from pathlib import Path

from .datasets import PARTITIONS, identity, leakage_query_key, normalized, qasper_papers, records


def audit(dataset):
    report, memberships = {}, {}
    for part in PARTITIONS:
        counts, types, answerability, issues = Counter(), Counter(), Counter(), Counter()
        group_sizes, hop_counts = Counter(), Counter()
        questions, ids, docs = Counter(), Counter(), Counter()
        texts, lineage, titles_and_texts = set(), set(), set()
        no_complete, development_keys = [], []
        for row in records(dataset, part):
            counts["questions"] += 1
            ids[row.id] += 1
            questions[leakage_query_key(row.query)] += 1
            answerability[row.answerability] += 1
            group_sizes.update(map(len, row.evidence_groups))
            if row.hops:
                hop_counts[len(row.hops)] += 1
            counts["unique_sufficient_groups_sum"] += len(row.evidence_groups)
            counts["reference_rows"] += len(row.references)
            counts["questions_with_references"] += bool(row.references)
            counts["reference_answer_values"] += sum(len(ref.answers) for ref in row.references)
            counts["questions_with_complete_group"] += bool(row.evidence_groups)
            if not row.evidence_groups and row.answerability in {"answerable", "mixed"}:
                no_complete.append(row.id)
            counts["raw_evidence_occurrences"] += sum(ref.evidence_count for ref in row.references)
            counts["mapped_evidence_occurrences"] += sum(len(ref.evidence) for ref in row.references)
            counts["references_with_complete_group"] += sum(bool(ref.group) for ref in row.references)
            for ref in row.references:
                types[ref.kind] += 1
                issues.update(ref.issues)
            if row.source_document_id and row.source_document_id not in docs:
                counts["retrievable_unit_occurrences"] += len(row.units)
                docs[row.source_document_id] += 1
                texts.update(identity(normalized(unit.text)) for unit in row.units)
            if dataset == "musique-ans":
                counts["supplied_collections"] += 1
                counts["retrievable_unit_occurrences"] += len(row.units)
                doc_keys = frozenset(unit.document_id for unit in row.units)
                text_keys = frozenset(identity(normalized(unit.text)) for unit in row.units)
                # The release exposes source-question IDs for labelled partitions only.
                hop_keys = frozenset(hop.id for hop in row.hops)
                docs.update(doc_keys)
                texts.update(text_keys)
                lineage.update(hop_keys)
                titles_and_texts.update((unit.document_id, identity(normalized(unit.text))) for unit in row.units)
                if part != "test":
                    development_keys.append((doc_keys, text_keys, hop_keys))
        if dataset == "qasper":
            paper_units = {f"qasper:{key}": paper["title"] for _, _, key, paper in qasper_papers(
                Path("data/research-2/phase-2/raw"), part
            )}
            counts["source_papers"] = len(paper_units)
            counts["papers_without_questions"] = len(paper_units.keys() - docs.keys())
            docs.update(paper_units.keys() - docs.keys())
            titles_and_texts.update(leakage_query_key(title) for title in paper_units.values() if title)
        counts["document_ids"] = len(docs)
        counts["distinct_normalized_paragraph_texts"] = len(texts)
        counts["duplicate_question_ids_excess"] = sum(n-1 for n in ids.values())
        counts["duplicate_normalized_questions_excess"] = sum(n-1 for n in questions.values())
        report[part] = dict(counts=dict(counts), types=dict(types), answerability=dict(answerability),
                            issues=dict(issues), group_sizes=dict(group_sizes), hops=dict(hop_counts),
                            answerable_or_mixed_without_complete_group=no_complete)
        memberships[part] = dict(ids=set(ids), questions=set(questions), docs=set(docs), texts=texts,
                                 lineage=lineage, titles_and_texts=titles_and_texts,
                                 development_keys=development_keys)
    overlaps = {}
    for a, b in combinations(PARTITIONS, 2):
        overlaps[f"{a}/{b}"] = {key: len(memberships[a][key] & memberships[b][key])
                                for key in ("ids", "questions", "docs", "texts", "lineage", "titles_and_texts")}
    quarantine = {}
    if dataset == "musique-ans":
        for a, b in (("train", "test"), ("dev", "test"), ("train", "dev")):
            target = memberships[b]
            rows = memberships[a]["development_keys"]
            flags = Counter()
            for docs, texts, hops in rows:
                conditions = {"title": bool(docs & target["docs"]), "paragraph": bool(texts & target["texts"]),
                              "observed_lineage": bool(hops & target["lineage"])}
                flags.update(k for k, v in conditions.items() if v)
                flags["any_observed"] += any(conditions.values())
            quarantine[f"{a}/{b}"] = dict(flags)
    return dict(partitions=report, cross_partition=overlaps, quarantine_diagnostics=quarantine)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    from time import perf_counter
    start = perf_counter()
    combined = {dataset: audit(dataset) for dataset in ("qasper", "musique-ans")}
    with options.output.open("x", encoding="utf-8") as stream:
        json.dump(combined, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(f"Completed both dataset audits in {perf_counter() - start:.2f}s")
