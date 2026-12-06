"""Add a joint-evidence probability sample without reopening a sealed retrieval run."""

import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.annotation import workspace
from app.benchmark_data.expansion import check_seal, seal
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.exploratory_report import REVIEW_PROTOCOL, json_lines, write_table
from app.evaluation.phase4d import run_git

SCHEMA = "exploratory-context-workload-v2"
JOINT_SEED = 42049
JOINT_DRAW = 10


def supplement(pool: list[dict], initial: dict, joint: set[str]) -> list[dict]:
    entries = {row["context_id"]: row for row in pool}
    parent = {row["context_id"] for row in initial["selected"]}
    if len(entries) != len(pool) or not parent | joint <= entries.keys():
        raise ValueError("Inconsistent or duplicate review units")
    drawn = set(Random(JOINT_SEED).sample(sorted(joint), min(JOINT_DRAW, len(joint))))
    results = []
    base_p = initial["representative_draw_size"] / len(pool) if pool else 0
    joint_p = len(drawn) / len(joint) if joint else 0
    for cid in sorted(parent | drawn):
        priority = entries[cid]["priority"]
        stratum = initial["strata"][priority]
        prior_p = stratum["draw_size"] / stratum["population"]
        probability = 1 - (1 - base_p) * (1 - prior_p) * (1 - (joint_p if cid in joint else 0))
        results.append({"context_id": cid, "parent_draw": cid in parent, "joint_draw": cid in drawn,
                        "joint_evidence": cid in joint, "inclusion_probability": probability})
    return results


def create(run: Path, release: Path, output: Path) -> None:
    check_seal(run)
    pool = [json.loads(line) for line in (run / "human-context-pool.jsonl").read_text(encoding="utf-8").splitlines()]
    initial = read_json(run / "human-review-sampling.json")
    catalog = read_json(workspace(release) / "inputs/catalog.json")["entries"]
    entries = {row["context_id"]: row for row in pool}
    joint = set()
    for cid, row in entries.items():
        entry = catalog[row["question_id"]]
        if entry["question_version"] != row["question_version"] or row["partition"] not in {"train", "validation"}:
            raise ValueError("Review unit has the wrong version or partition")
        if any(len(group["items"]) > 1 for group in entry["record"]["gold_evidence_groups"]):
            joint.add(cid)
    sampled = supplement(pool, initial, joint)
    output.mkdir(parents=True, exist_ok=False)
    metadata = ("context_id", "context_schema", "question_id", "question_version")
    packets = []
    for sample in sampled:
        row = entries[sample["context_id"]]
        packets.append({**{key: row[key] for key in (*metadata, "query", "supplied_ids", "representative_payload_sha256")},
                        "passages": [{key: evidence[key] for key in ("evidence_id", "source", "text")}
                                     for evidence in json.loads(row["representative_payload"])]})
    json_lines(output / "review-packets.jsonl", packets)
    write_table(output / "human-review-blank.csv", [{key: row[key] for key in metadata} for row in packets],
                [*metadata, "reviewer_id", "reviewed_at", "duration_minutes", "sufficiency",
                 "supporting_ids", "unresolved_requirements", "contradictory_ids", "rationale"])
    counts = Counter()
    for row in sampled:
        counts["joint_evidence_selected"] += row["joint_evidence"]
        counts["joint_draw"] += row["joint_draw"]
        counts["new_joint_contexts"] += row["joint_draw"] and not row["parent_draw"]
    atomic_json(output / "manifest.json", {
        "schema": SCHEMA, "parent_run": run.name, "parent_seal_sha256": file_sha256(run / "SHA256SUMS.txt"),
        "sampling_code_sha256": file_sha256(Path(__file__)), "joint_pool": len(joint), "seed": JOINT_SEED,
        "parent_unique_sample": len(initial["selected"]), "unique_sample": len(sampled), **counts,
        "judgments_populated": 0, "git": run_git(release.parents[2]), "selected": sampled,
    })
    text = REVIEW_PROTOCOL.replace("human-review-packets.jsonl", "review-packets.jsonl")
    text += ("\nThis packet supersedes the initial workload for annotation use. It preserves the sealed "
             "parent retrieval run and adds an independent uniform joint-evidence draw. The probability "
             "combines the initial uniform draw, the initial applicable stratum draw, and the joint "
             "evidence draw when eligible. Review a shared context ID only once across packets.\n")
    atomic_bytes(output / "protocol.md", text.encode())
    seal(output)
    check_seal(run)
    check_seal(output)
    print(f"Sealed {len(sampled)} review units including {counts['joint_evidence_selected']} joint-evidence cases")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    project = Path.cwd()
    run = args.run.resolve()
    base = project / "data/experiments"
    if run.parent != (base / "phase4d").resolve():
        parser.error("Select a sealed Phase 4D run")
    create(run, project / "data/benchmarks/academic-multidomain-v1",
           base / "phase4d-review" / (run.name + "-workload-v2"))


if __name__ == "__main__":
    main()
