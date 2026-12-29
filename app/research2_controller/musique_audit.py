"""Overlap of public labelled MuSiQue splits. No retrieval or official test reads."""

import argparse
from collections import Counter
import json
from pathlib import Path

from app.research2_benchmarks.datasets import identity, leakage_query_key, normalized, records
from app.research2_benchmarks.windows_memory import process_memory


def keys(row):
    documents = {u.document_id for u in row.units}
    paragraphs = {u.id: identity(normalized(u.text)) for u in row.units}
    gold = {paragraphs[uid] for group in row.evidence_groups for uid in group}
    groups = {identity("\n".join(sorted(paragraphs[uid] for uid in group))) for group in row.evidence_groups}
    return dict(question={leakage_query_key(row.query)}, title=documents,
                paragraph=set(paragraphs.values()), gold=gold, gold_group=groups,
                hop_id={h.id for h in row.hops},
                hop_text={leakage_query_key(h.question) for h in row.hops})


def components(rows, fields):
    parent = list(range(len(rows)))

    def representative(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    first = {}
    for i, row in enumerate(rows):
        for field in fields:
            for value in row[field]:
                prior = first.setdefault((field, value), i)
                parent[representative(i)] = representative(prior)
    sizes = Counter(representative(i) for i in range(len(rows)))
    return {"components": len(sizes), "largest": max(sizes.values(), default=0),
            "largest_ten_sizes": sorted(sizes.values(), reverse=True)[:10],
            "outside_largest": len(rows) - max(sizes.values(), default=0)}


def audit():
    train = {}
    ntrain = 0
    for row in records("musique-ans", "train"):
        ntrain += 1
        for field, entries in keys(row).items():
            train.setdefault(field, set()).update(entries)
    dev = [keys(row) for row in records("musique-ans", "dev")]
    dev_values = {field: set().union(*(r[field] for r in dev)) for field in train}
    cross = {field: {"shared_keys": len(values & dev_values[field]),
                     "dev_rows_with_overlap": sum(bool(r[field] & values) for r in dev)}
             for field, values in train.items()}
    cross["train_gold_in_dev_candidates"] = len(train["gold"] & dev_values["paragraph"])
    cross["dev_gold_in_train_candidates"] = len(dev_values["gold"] & train["paragraph"])
    strict = ("question", "title", "paragraph", "hop_id", "hop_text")
    evidence = ("question", "gold", "hop_id", "hop_text")
    isolated_dev = [row for row in dev if not any(row[field] & train[field] for field in strict)]
    surviving_train = sum(not any(vals & dev_values[field] for field, vals in keys(row).items() if field in strict)
                          for row in records("musique-ans", "train"))
    exact = {}
    for split in ("train", "dev"):
        questions = Counter(row.query for row in records("musique-ans", split))
        exact[split] = questions
    return dict(train_records=ntrain, dev_records=len(dev), overlap=cross,
                literal_question_counts={"train_excess": sum(n-1 for n in exact["train"].values()),
                                         "dev_excess": sum(n-1 for n in exact["dev"].values()),
                                         "train_dev_shared": len(exact["train"].keys() & exact["dev"].keys())},
                strict_dev=components(dev, strict), evidence_only_dev=components(dev, evidence),
                strict_dev_against_all_train=len(isolated_dev),
                strict_dev_after_train_screen=components(isolated_dev, strict),
                strict_train_after_holding_all_dev=surviving_train,
                peak_working_set_bytes=process_memory().peak)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = audit()
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps(result, sort_keys=True))
