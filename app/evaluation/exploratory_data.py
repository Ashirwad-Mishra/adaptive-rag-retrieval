"""Version-bound experiment populations and outcome-blind split proposals."""

from collections import Counter
from pathlib import Path

from app.benchmark_data.annotation import answerability, workspace
from app.benchmark_data.annotation_packet import review_snapshot
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.schema import QuestionRecord, decode, read_json
from app.benchmark_data.single_review import VERSION, validation_tier
from app.benchmark_data.splitting import DEFAULT_RATIOS, SPLITS, connected_questions, plan_split

SPLIT_SEED = 42041
POPULATION_SCHEMA = "experimental-populations-v1"
SPLIT_SCHEMA = "exploratory-split-v1"
HUMAN_TIERS = ("single_reviewer_validated", "independently_validated",
               "independently_validated_and_adjudicated")
POPULATIONS = {
    "historical-100": "historical",
    "ai-candidates-250": "unreviewed_candidate_release",
    "single-reviewer": HUMAN_TIERS[0],
    "independently-validated": HUMAN_TIERS[1],
    "adjudicated": HUMAN_TIERS[2],
}


def bind(payload: dict) -> dict:
    return {**payload, "fingerprint": fingerprint(payload)}


def check_binding(payload: dict) -> None:
    if payload.get("fingerprint") != fingerprint({k: v for k, v in payload.items() if k != "fingerprint"}):
        raise ValueError("Manifest content does not match its fingerprint")


def member(entry: dict, tier: str, corpus: str) -> dict:
    row = entry["record"]
    annotations = [row["gold_evidence_groups"], answerability(entry), entry["context"]]
    return {
        "question_id": row["question_id"], "question_version": entry["question_version"],
        "evidence_version": "annotation-evidence-v1:" + fingerprint(annotations),
        "validation_tier": tier, "corpus_fingerprint": corpus, "source_release": entry["source_release"],
        "provenance": row["provenance"], "facets": entry["facets"],
    }


def population_registry(release: Path, historical: Path, historical_corpus: str, corpus: str) -> tuple[dict, dict, set]:
    original = workspace(release)
    catalog = read_json(original / "inputs/catalog.json")
    entries = catalog["entries"]
    revised, reviews, decisions, events, _, calibration = review_snapshot(original.with_name(VERSION))
    populations = {name: [] for name in POPULATIONS}
    for entry in entries.values():
        populations["ai-candidates-250"].append(member(entry, POPULATIONS["ai-candidates-250"], corpus))
    for qid, entry in revised.items():
        key = qid, entry["question_version"]
        tier = validation_tier(entry, reviews.get(key, {}), decisions.get(key, {}))
        for name, required in POPULATIONS.items():
            if required in HUMAN_TIERS and tier == required:
                populations[name].append(member(entry, tier, corpus))
    historic_rows = read_json(historical)
    for row in historic_rows:
        annotations = {key: row[key] for key in ("relevant_documents", "relevant_pages", "relevant_chunks", "evidence")}
        populations["historical-100"].append({
            "question_id": str(row["id"]), "question_version": "legacy-question-v1:" + fingerprint(row),
            "evidence_version": "legacy-evidence-v1:" + fingerprint(annotations),
            "validation_tier": "historical", "corpus_fingerprint": historical_corpus,
            "provenance": {"path": historical.as_posix(), "original_split": row["split"],
                           "evidence_source": "historical annotations; later human tiers are unverified"},
        })
    manifest = bind({
        "schema": POPULATION_SCHEMA, "benchmark": release.name,
        "sources": {"catalog_sha256": file_sha256(original / "inputs/catalog.json"),
                    "calibration_sha256": file_sha256(original / "inputs/calibration.json"),
                    "human_ledger_event_fingerprint": fingerprint(events),
                    "historical_dataset_sha256": file_sha256(historical)},
        "populations": {name: {"count": len(rows), "members": sorted(rows, key=lambda row: row["question_id"])}
                        for name, rows in populations.items()},
    })
    return manifest, entries, {row["question_id"] for row in calibration["records"]}


def select_population(registry: dict, population: str, mode: str, minimum_tier: str | None = None) -> dict:
    check_binding(registry)
    if mode not in {"exploratory", "confirmatory"} or population not in POPULATIONS:
        raise ValueError("Unknown population or experiment mode")
    rows = registry["populations"][population]["members"]
    ids = [row["question_id"] for row in rows]
    if len(ids) != len(set(ids)) or any(
        not all(row.get(field) for field in ("question_version", "evidence_version", "corpus_fingerprint"))
        or row["validation_tier"] != POPULATIONS[population] for row in rows
    ):
        raise ValueError("Invalid population identities, versions or tier")
    if mode == "confirmatory" and (
        not rows or minimum_tier not in HUMAN_TIERS
        or any(row["validation_tier"] not in HUMAN_TIERS[HUMAN_TIERS.index(minimum_tier):] for row in rows)
    ):
        raise ValueError("Population does not satisfy the declared confirmatory validation tier")
    return bind({"schema": POPULATION_SCHEMA, "registry_fingerprint": registry["fingerprint"],
                 "population": population, "mode": mode, "minimum_tier": minimum_tier, "members": rows})


def split_proposal(entries: dict, chunks: list, calibration: set, population: dict, *,
                   protocol: str = "fixed_corpus", heldout_domain: str | None = None) -> dict:
    check_binding(population)
    bound = {row["question_id"]: row for row in population["members"]}
    if (set(entries) != set(bound)
            or any(member(entry, row["validation_tier"], row["corpus_fingerprint"]) != row
                   for qid, row in bound.items() for entry in (entries[qid],))):
        raise ValueError("Question version or evidence does not match selected population")
    records = [decode(entry["record"], QuestionRecord) for entry in entries.values()]
    base = "unseen_document" if protocol == "cross_domain" else protocol
    groups, links = connected_questions(records, chunks, base)
    calibration_linked = {qid for group in groups if set(group) & calibration for qid in group}
    if protocol == "cross_domain":
        domain_ids = {qid for qid, entry in entries.items() if entry["facets"]["domain"] == heldout_domain}
        forced_test = {qid for group in groups if set(group) & domain_ids for qid in group}
        if not forced_test or forced_test & calibration_linked:
            raise ValueError("Held-out domain is missing or overlaps calibration-connected components")
    else:
        if heldout_domain is not None:
            raise ValueError("Held-out domain requires cross-domain protocol")
        forced_test = set()
    remaining = [row for row in records if row.question_id not in calibration_linked | forced_test]
    forced = {"train": calibration_linked, "validation": set(), "test": forced_test}
    residual = {split: max(0, ratio * len(records) - len(forced[split]))
                for split, ratio in DEFAULT_RATIOS.items()}
    if protocol == "cross_domain":
        residual["test"] = 0
    total = sum(residual.values())
    ratios = {split: value / total for split, value in residual.items()} if total else DEFAULT_RATIOS
    proposal = plan_split(remaining, chunks, base, seed=SPLIT_SEED, ratios=ratios)
    splits = {}
    for name in SPLITS:
        identifiers = sorted(set(proposal["splits"][name]["question_ids"]) | forced[name])
        target = DEFAULT_RATIOS[name] * len(records)
        splits[name] = {"question_ids": identifiers, "actual_count": len(identifiers), "target_count": target,
                        "count_delta": len(identifiers) - target,
                        "actual_ratio": len(identifiers) / len(records) if records else 0,
                        "distributions": {facet: dict(Counter(entries[qid]["facets"][facet] for qid in identifiers))
                                          for facet in ("domain", "category", "difficulty", "reasoning_type",
                                                        "answerability_detail")}}
    components = [sorted(group) for group in groups]
    return bind({"schema": SPLIT_SCHEMA, "protocol": protocol, "heldout_domain": heldout_domain,
                 "population_fingerprint": population["fingerprint"], "seed": SPLIT_SEED,
                 "target_ratios": DEFAULT_RATIOS, "status": "exploratory_proposal",
                 "calibration_linked_ids": sorted(calibration_linked), "link_counts": links,
                 "components": components, "splits": splits})


def permitted_ids(split: dict, population: dict) -> dict[str, str]:
    check_binding(split)
    check_binding(population)
    if (split["schema"] != SPLIT_SCHEMA or split["population_fingerprint"] != population["fingerprint"]
            or population["mode"] != "exploratory"):
        raise ValueError("Collector requires a bound exploratory split and population")
    assigned = {}
    for name in SPLITS:
        for qid in split["splits"][name]["question_ids"]:
            if qid in assigned:
                raise ValueError("Split assigns a question more than once")
            assigned[qid] = name
    members = {row["question_id"] for row in population["members"]}
    flattened = [qid for group in split["components"] for qid in group]
    if set(assigned) != members or set(flattened) != members or len(flattened) != len(members):
        raise ValueError("Split membership differs from population")
    if any(len({assigned[qid] for qid in group}) != 1 for group in split["components"]):
        raise ValueError("A leakage component crosses partitions")
    if any(assigned.get(qid) != "train" for qid in split["calibration_linked_ids"]):
        raise ValueError("Calibration-linked sample appears outside exploratory training")
    return {qid: label for qid, label in assigned.items() if label in {"train", "validation"}}
