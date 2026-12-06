"""Validate the sealed sufficiency workload and import later human judgments."""

import argparse
import csv
from collections import defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import StringIO
from math import isfinite
from pathlib import Path
from time import perf_counter_ns
from uuid import uuid4

from app.adaptive.query_routing import Strategy
from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.annotation import identity
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.retrieval_indexes import BM25_FILE, load_bm25
from app.benchmark_data.schema import read_json
from app.benchmark_data.validation import dated_timestamp
from app.evaluation.router_training_data import guarded_partition, ingest, lines
from app.evaluation.run_manifest import utc_timestamp
from app.evaluation.sufficiency_metrics import classification_metrics
from app.rag.evidence_context import ContextLimits, EvidenceContext, build_context
from app.rag.query_routed import Evidence, Hit, RetrievalAccounting
from app.rag.sufficiency import AssessmentInput, AssessmentState, assessment_error, validate_assessment

BINDING = ("context_id", "context_schema", "question_id", "question_version")
JUDGMENTS = ("reviewer_id", "reviewed_at", "duration_minutes", "sufficiency", "supporting_ids",
             "unresolved_requirements", "contradictory_ids", "rationale")
HEADER = (*BINDING, *JUDGMENTS)
CONTEXT_SCHEMA = "exploratory-context-review-v1"
EMPTY_ACCOUNTING = RetrievalAccounting(0, 0, 0, 0, 0, ())


@dataclass(frozen=True)
class BoundContext:
    packet: dict
    context: EvidenceContext
    phase: str


def review_root(inputs) -> Path:
    return inputs.parent.parent.parent / "phase4d-review" / (inputs.parent.name + "-workload-v2")


def rebuild_context(packet: dict, archived: dict, observation: dict, documents: dict) -> EvidenceContext:
    job = observation["job"]
    if job["question_id"] != packet["question_id"] or job["question_version"] != packet["question_version"]:
        raise ValueError("Saved retrieval observation belongs to a different question version")
    evidence = Evidence(Strategy(job["strategy"]), tuple(
        Hit(documents[entry["chunk_id"]], entry["score"]) for entry in observation["ranked"]))
    context = build_context((evidence,), ContextLimits())
    payload_hash = sha256(context.payload.encode()).hexdigest()
    if (payload_hash != packet["representative_payload_sha256"]
            or context.payload != archived["representative_payload"]
            or payload_hash != archived["representative_payload_sha256"]
            or context.supplied_ids != tuple(packet["supplied_ids"])):
        raise ValueError("Exact supplied context or origin payload differs")
    if packet["context_schema"] != CONTEXT_SCHEMA or packet["context_id"] != fingerprint(
        [CONTEXT_SCHEMA, packet["question_id"], packet["question_version"], context.supplied_ids]
    ):
        raise ValueError("Invalid context schema or identifier")
    passages = [{"evidence_id": item.evidence_id, "source": asdict(item.source), "text": item.text}
                for item in context.items]
    if packet["passages"] != passages:
        raise ValueError("Blind packet passage provenance or text differs")
    return context


def load_workload(inputs, release: Path, documents: dict | None = None) -> dict[str, BoundContext]:
    root = review_root(inputs)
    check_seal(root)
    if file_sha256(root / "SHA256SUMS.txt") != inputs.workload_seal:
        raise ValueError("Review workload differs from the verified seal")
    manifest = read_json(root / "manifest.json")
    packets = lines(root / "review-packets.jsonl")
    selected = {row["context_id"] for row in manifest["selected"]}
    if len(packets) != 39 or {row["context_id"] for row in packets} != selected or len(selected) != 39:
        raise ValueError("The sealed 39-context workload membership changed")
    archive = {row["context_id"]: row for row in lines(inputs.parent / "human-context-pool.jsonl")
               if row["context_id"] in selected}
    observations = {item["job_id"]: item for item in inputs.observations}
    if documents is None:
        store = load_bm25(release / "indexes/retrieval-minilm-v1/corpus-50" / BM25_FILE)
        documents = {doc.metadata["chunk_id"]: doc for doc in store.documents}
    result = {}
    for packet in packets:
        qid = packet["question_id"]
        phase = archive[packet["context_id"]]["partition"]
        guarded_partition(qid, phase, inputs.phases)
        entry = inputs.entries[qid]
        if packet["query"] != entry["record"]["question"] or packet["question_version"] != entry["question_version"]:
            raise ValueError("Workload question text or version changed")
        source = archive[packet["context_id"]]
        observation = observations[source["variants"][0]["observation"]]
        context = rebuild_context(packet, source, observation, documents)
        result[packet["context_id"]] = BoundContext(packet, context, phase)
    if parse_judgments((root / "human-review-blank.csv").read_bytes(), result):
        raise ValueError("Sealed blank template unexpectedly contains judgments")
    return result


def assess_workload(contexts: dict, assessors: dict) -> list[dict]:
    """An injected assessor may be a local classifier or a structured mocked provider."""
    rows = []
    for name, assessor in assessors.items():
        for unit in contexts.values():
            begun = perf_counter_ns()
            request = AssessmentInput(unit.packet["query"], unit.context, EMPTY_ACCOUNTING)
            try:
                result = validate_assessment(assessor.assess(request), unit.context)
            except Exception:
                result = assessment_error(name, "runner-v1", "assessment_adapter_failure")
            rows.append({**{key: unit.packet[key] for key in BINDING}, "method_alias": name,
                         "assessed_payload_sha256": unit.packet["representative_payload_sha256"],
                         "assessment_wall_ns": perf_counter_ns() - begun, "assessment": asdict(result)})
    return rows


def parse_judgments(raw: bytes, contexts: dict) -> list[dict]:
    csv_rows = csv.DictReader(StringIO(raw.decode("utf-8-sig"), newline=""))
    if tuple(csv_rows.fieldnames or ()) != HEADER:
        raise ValueError("Use the exact sealed review CSV template headers")
    result = []
    seen = set()
    for row in csv_rows:
        if None in row or any(row[key] is None for key in HEADER):
            raise ValueError("Invalid row width in review CSV")
        unit = contexts.get(row["context_id"])
        if unit is None or any(row[key] != unit.packet[key] for key in BINDING):
            raise ValueError("CSV question/context identifier or version does not match the sealed packet")
        if not any(row[key].strip() for key in JUDGMENTS):
            continue
        actor = identity(row["reviewer_id"])
        key = (row["context_id"], actor)
        if not actor or not dated_timestamp(row["reviewed_at"]) or not row["rationale"].strip() or key in seen:
            raise ValueError("A genuine review requires a unique reviewer, timestamp and rationale")
        seen.add(key)
        duration = float(row["duration_minutes"])
        if not isfinite(duration) or duration <= 0:
            raise ValueError("Review duration must be a positive finite number")
        decision = AssessmentState(row["sufficiency"])
        if decision is AssessmentState.ERROR:
            raise ValueError("Execution errors are not human semantic labels")
        supporting = tuple(item.strip() for item in row["supporting_ids"].split(";") if item.strip())
        contradictory = tuple(item.strip() for item in row["contradictory_ids"].split(";") if item.strip())
        if any(len(ids) != len(set(ids)) or not set(ids) <= set(unit.context.supplied_ids)
               for ids in (supporting, contradictory)):
            raise ValueError("Review cites unknown or duplicated evidence IDs")
        unresolved = row["unresolved_requirements"].strip()
        if decision is AssessmentState.SUFFICIENT and (not supporting or contradictory or unresolved):
            raise ValueError("Sufficient requires support and no unresolved requirement or contradiction")
        if decision is AssessmentState.PARTIAL and (not supporting or not unresolved):
            raise ValueError("Partial requires at least one supporting ID and an unresolved requirement")
        result.append({**row, "duration_minutes": duration, "reviewer_key": actor,
                       "sufficiency": decision.value, "representative_payload_sha256":
                       unit.packet["representative_payload_sha256"]})
    return result


def human_metrics(predictions: list[dict], judgments: list[dict]) -> dict:
    per_reviewer = defaultdict(list)
    for row in judgments:
        per_reviewer[row["reviewer_key"]].append(row)
    methods = defaultdict(dict)
    for prediction in predictions:
        methods[prediction["method_alias"]][prediction["context_id"]] = prediction
    report = []
    for actor, rows in sorted(per_reviewer.items()):
        for method, values in sorted(methods.items()):
            gold, predicted = [], []
            for row in rows:
                decision = values[row["context_id"]]
                if (decision["assessed_payload_sha256"] != row["representative_payload_sha256"]
                        or any(decision[key] != row[key] for key in BINDING)):
                    raise ValueError("Prediction and human judgment have different evidence versions")
                gold.append(AssessmentState(row["sufficiency"]))
                predicted.append(AssessmentState(decision["assessment"]["state"]))
            report.append({"reviewer": actor, "method": method, "metrics": classification_metrics(gold, predicted)})
    return {"semantic_judgment_count": len(judgments), "reviewer_summaries": report,
            "aggregation": "Per-reviewer unweighted descriptive metrics. No artificial consensus or agreement."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--human-csv", type=Path, required=True)
    args = parser.parse_args()
    project = Path.cwd()
    run = args.run.resolve()
    if run.parent != (project / "data/experiments/phase4f2").resolve():
        parser.error("Select a sealed Phase 4F.2 run")
    check_seal(run)
    inputs = ingest(project)
    release = project / "data/benchmarks/academic-multidomain-v1"
    workload = load_workload(inputs, release)
    raw = args.human_csv.read_bytes()
    judgments = parse_judgments(raw, workload)
    if not judgments:
        raise ValueError("No populated human judgments. No evaluation was written.")
    report = human_metrics(lines(run / "sufficiency-machine-assessments.jsonl"), judgments)
    output = project / "data/experiments/sufficiency-human-evaluations" / (
        utc_timestamp().replace(":", "").replace(".", "") + "-" + uuid4().hex[:10])
    output.mkdir(parents=True)
    atomic_bytes(output / "source-human-review.csv", raw)
    atomic_json(output / "human-evaluation.json", {**report, "study_seal_sha256": file_sha256(run / "SHA256SUMS.txt"),
                                                    "workload_seal_sha256": inputs.workload_seal,
                                                    "human_source_sha256": sha256(raw).hexdigest(),
                                                    "import_validated_rows": judgments})
    from app.benchmark_data.expansion import seal
    seal(output)
    print(f"Saved {len(judgments)} bound human judgments and metrics to {output}")


if __name__ == "__main__":
    main()
