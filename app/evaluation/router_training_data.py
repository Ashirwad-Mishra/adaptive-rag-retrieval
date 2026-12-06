"""Bind Phase 4E to the sealed Phase 4D retrieval and supervision records."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path

from app.adaptive.query_features import FEATURE_NAMES, FEATURE_SCHEMA, extract_query_features
from app.benchmark_data.annotation import workspace
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.schema import read_json
from app.evaluation.exploratory_data import check_binding, permitted_ids
from app.evaluation.exploratory_metrics import routing_supervision
from app.evaluation.local_retrieval import STRATEGIES, canonical

PARENT_NAME = "2026-12-06T071019962344+0000-01e26082da"
SCOPE = "router-training-phase4e-v1"
OBJECTIVES = ("reciprocal_rank", "complete_evidence", "quality_first", "quality_cost_utility")
TARGET_POLICIES = ("phase4d_order", "cost_secondary")
PRIMARY = "independent-top5"
EXPANDED = "independent-top20-expanded-hybrid"


def lines(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


@dataclass(frozen=True)
class Inputs:
    parent: Path
    parent_seal: str
    workload_seal: str
    split: dict
    scope: dict
    examples: dict[str, dict]
    entries: dict[str, dict]
    groups: dict[str, str]
    metrics: dict[tuple[str, str, str], dict]
    observations: list[dict]
    phases: dict[str, str]

    def records(self, partition: str, *, informative_only: bool = False) -> list[dict]:
        if partition not in {"train", "validation"}:
            raise ValueError("Held-out data is outside Phase 4E")
        return [row for row in self.examples.values() if row["partition"] == partition
                and (not informative_only or not row["all_strategy_miss"])]


def guarded_partition(identifier: str, partition: str, allowed: dict[str, str]) -> None:
    if partition not in {"train", "validation"} or allowed.get(identifier) != partition:
        raise ValueError("Question is held out or has an invalid split binding")


def ingest(project: Path) -> Inputs:
    data = project / "data"
    parent = data / "experiments" / "phase4d" / PARENT_NAME
    workload = data / "experiments" / "phase4d-review" / (PARENT_NAME + "-workload-v2")
    check_seal(parent)
    check_seal(workload)
    parent_seal = file_sha256(parent / "SHA256SUMS.txt")
    if read_json(workload / "manifest.json")["parent_seal_sha256"] != parent_seal:
        raise ValueError("Review workload belongs to another run")
    registry = read_json(parent / "dataset-population.json")
    for key in ("registry", "selected"):
        check_binding(registry[key])
    selected = registry["selected"]
    split = read_json(parent / "exploratory-split.json")
    authorized = permitted_ids(split, selected)
    versions = {row["question_id"]: row["question_version"] for row in selected["members"]}
    release = data / "benchmarks" / registry["registry"]["benchmark"]
    catalog = workspace(release) / "inputs" / "catalog.json"
    if file_sha256(catalog) != registry["registry"]["sources"]["catalog_sha256"]:
        raise ValueError("Question catalog fingerprint changed")
    entries = {qid: row for qid, row in read_json(catalog)["entries"].items() if qid in authorized}

    def check(row):
        qid = row["question_id"]
        guarded_partition(qid, row["partition"], authorized)
        if row["question_version"] != versions[qid] or entries[qid]["question_version"] != versions[qid]:
            raise ValueError("Question version differs from the sealed input")

    metrics = {}
    for row in lines(parent / "per-query-metrics.jsonl"):
        check(row)
        if row["corpus"] == 50:
            key = (row["question_id"], row["configuration"], row["strategy"])
            if key in metrics:
                raise ValueError("Duplicate benchmark outcome")
            metrics[key] = row
    examples = {}
    for row in lines(parent / "routing-supervision.jsonl"):
        check(row)
        qid = row["question_id"]
        expected = routing_supervision(entries[qid], {method: metrics[qid, PRIMARY, method] for method in STRATEGIES})
        if canonical(row) != canonical(expected) or qid in examples:
            raise ValueError("Supervision cannot be reproduced from the authorized observations")
        if row["feature_schema"] != FEATURE_SCHEMA or tuple(row["feature_names"]) != FEATURE_NAMES:
            raise ValueError("Feature schema differs from runtime")
        if tuple(row["features"]) != extract_query_features(entries[qid]["record"]["question"]).values:
            raise ValueError("Stored feature vector differs from runtime")
        examples[qid] = row
    counts = Counter((row["partition"], row["all_strategy_miss"]) for row in examples.values())
    if counts != {("train", False): 95, ("train", True): 43, ("validation", False): 32,
                  ("validation", True): 13}:
        raise ValueError("Unexpected Phase 4E populations")
    observations = lines(parent / "observations.jsonl")
    for row in observations:
        check(row["job"])
    groups = {qid: fingerprint(component) for component in split["components"] for qid in component if qid in authorized}
    return Inputs(parent, parent_seal, file_sha256(workload / "SHA256SUMS.txt"), split,
                  read_json(parent / "query-scope.json"), dict(sorted(examples.items())), entries, groups,
                  metrics, observations, authorized)


def targets(row: dict, objective: str, policy: str) -> str | None:
    if objective not in OBJECTIVES or policy not in TARGET_POLICIES:
        raise ValueError("Unsupported target policy")
    preferred = row["objectives"][objective]["preferred_strategies"]
    if row["all_strategy_miss"]:
        if preferred:
            raise ValueError("All-strategy miss must remain unlabeled")
        return None
    if not preferred:
        raise ValueError("Informative examples require preferred strategies")
    if policy == "phase4d_order":
        return next(method for method in STRATEGIES if method in preferred)
    outcomes = row["per_strategy"]
    return min(preferred, key=lambda method: (outcomes[method]["backend_calls"],
                                               round(outcomes[method]["retrieval_ms"]), STRATEGIES.index(method)))


def population_manifest(inputs: Inputs, partition: str) -> dict:
    records = inputs.records(partition)
    rows = [{"question_id": row["question_id"], "question_version": row["question_version"],
             "group": inputs.groups[row["question_id"]], "all_strategy_miss": row["all_strategy_miss"],
             "feature_and_target_sha256": fingerprint(row)} for row in records]
    return {"schema": SCOPE, "partition": partition, "feature_schema": FEATURE_SCHEMA,
            "feature_names": FEATURE_NAMES, "parent_seal_sha256": inputs.parent_seal,
            "rows": rows, "fingerprint": fingerprint(rows)}


def repeated_latencies(inputs: Inputs) -> dict[str, dict[str, list[float]]]:
    """Prefer common matched repeats over overlapping smoke measurements."""
    grouped = defaultdict(dict)
    for row in inputs.observations:
        job = row["job"]
        if job["corpus"] != 50 or job["purpose"] not in {"common_timing", "smoke_timing"} or row["error"]:
            continue
        key = (job["question_id"], job["purpose"], job["strategy"])
        grouped[key][job["repetition"]] = row["timings_ns"]["retrieval_wall_ns"] / 1e6
    result = {}
    for qid in inputs.examples:
        for scope in ("common_timing", "smoke_timing"):
            rows = [grouped.get((qid, scope, method), {}) for method in STRATEGIES]
            if all(set(row) == {0, 1, 2} for row in rows):
                result[qid] = {method: [row[i] for i in range(3)] for method, row in zip(STRATEGIES, rows, strict=True)}
                break
    return result
