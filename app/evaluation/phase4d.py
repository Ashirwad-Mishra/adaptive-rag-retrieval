"""Collect and publish the bounded Phase 4D exploratory experiment."""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import json
from pathlib import Path
import platform
from random import Random
from subprocess import check_output
from time import perf_counter_ns
from uuid import uuid4

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.annotation import answerability
from app.benchmark_data.embeddings_local import local_embedder, offline_environment
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.processing import INDEX_VERSION, load_extraction
from app.benchmark_data.schema import read_json
from app.evaluation.exploratory_data import permitted_ids, population_registry, select_population, split_proposal
from app.evaluation.local_retrieval import SEARCH, STRATEGIES, Job, canonical, connect_checkpoint, job_id, open_index
from app.evaluation.run_manifest import hardware_info, installed_versions, utc_timestamp

CORPORA = (10, 25, 50)
ORDER_SEED = 42042
SMOKE_SEED = 42043
TIMING_REPETITIONS = 3
WARMUP_COUNT = 3
THREADS = 2
COLLECTION_SCHEMA = "phase4d-local-collection-v1"


def save_once(path: Path, payload: dict) -> None:
    if path.exists():
        if read_json(path) != payload:
            raise ValueError(f"Previously bound input changed: {path.name}")
    else:
        atomic_json(path, payload)


def index_inputs(release: Path) -> tuple[Path, dict]:
    base = release / "indexes" / INDEX_VERSION
    indexes = {size: read_json(base / f"corpus-{size}/index-manifest.json") for size in CORPORA}
    memberships = [set(indexes[size]["document_ids"]) for size in CORPORA]
    if not memberships[0] < memberships[1] < memberships[2]:
        raise ValueError("Corpora are not nested")
    return base, indexes


def bands(entries: dict, allowed: dict) -> list[str]:
    grouped = defaultdict(list)
    for qid, partition in sorted(allowed.items()):
        if partition == "train" and answerability(entries[qid]) == "fully_answerable":
            grouped[entries[qid]["facets"]["domain"]].append(qid)
    rng = Random(SMOKE_SEED)
    for subset in grouped.values():
        rng.shuffle(subset)
    domains = sorted(grouped)
    return [grouped[domain][i] for i in range(10) for domain in domains if i < len(grouped[domain])][:10]


def common_subset(entries: dict, permitted: dict, smallest_documents: set, smallest_chunks: set) -> dict:
    included = []
    rejected = Counter()
    for qid in sorted(permitted):
        entry = entries[qid]
        if answerability(entry) != "fully_answerable":
            rejected["not_fully_answerable"] += 1
            continue
        groups = entry["record"]["gold_evidence_groups"]
        if not groups or any(
            not group["items"] or any(item["document_id"] not in smallest_documents
                                       or item["chunk_id"] not in smallest_chunks for item in group["items"])
            for group in groups
        ):
            rejected["some_annotated_evidence_absent_from_smallest_corpus"] += 1
            continue
        included.append(qid)
    return {"question_ids": included, "partition_counts": dict(Counter(permitted[qid] for qid in included)),
            "domain_counts": dict(Counter(entries[qid]["facets"]["domain"] for qid in included)),
            "ineligible_counts": dict(rejected),
            "eligibility": "Fully answerable training or validation with every annotated item from every alternative in the smallest corpus"}


def jobs_for(entries: dict, allowed: dict, scope: dict) -> list[Job]:
    smoke, common = scope["smoke_ids"], scope["common"]["question_ids"]
    jobs = []
    rng = Random(ORDER_SEED)

    def add(purpose, corpus, identifiers, formats, repetitions=1):
        for repetition in range(repetitions):
            for qid in identifiers:
                for configuration in formats:
                    methods = list(STRATEGIES)
                    rng.shuffle(methods)
                    for strategy in methods:
                        if qid not in allowed:
                            raise ValueError("Held-out or unknown question in execution plan")
                        jobs.append(Job(purpose, corpus, qid, entries[qid]["question_version"], allowed[qid],
                                        strategy, configuration, repetition))

    primary = tuple(SEARCH)[:1]
    for corpus in (50, 10, 25):
        add("warmup", corpus, scope["warmup_ids"], primary)
        if corpus == 50:
            add("ranking", corpus, smoke, tuple(SEARCH))
            add("smoke_timing", corpus, smoke, primary, TIMING_REPETITIONS)
            add("ranking", corpus, sorted(set(allowed) - set(smoke)), tuple(SEARCH))
        else:
            add("ranking", corpus, common, tuple(SEARCH))
        add("common_timing", corpus, common, primary, TIMING_REPETITIONS)
    if len(jobs) != len({job_id(job) for job in jobs}):
        raise ValueError("Duplicate job plan")
    return jobs


def run_git(root: Path) -> dict:
    def run(*args):
        return check_output(["git", "--no-optional-locks", "-C", str(root), *args], encoding="utf-8").splitlines()
    return {"branch": run("branch", "--show-current")[0], "commit": run("rev-parse", "HEAD")[0],
            "status_porcelain_normal": run("status", "--porcelain=v1", "--untracked-files=normal"),
            "staged": run("diff", "--cached", "--name-only")}


def prepare(project: Path, release: Path, output: Path) -> tuple:
    index_base, indexes = index_inputs(release)
    legacy = project / "data/evaluation/adaptive_questions.json"
    historical_run = project / "data/runs/20261205T155626534119Z-c9e5bc8aeb3e4cf394d0248d42487431/manifest.json"
    preserved = read_json(historical_run)
    if file_sha256(legacy) != preserved["dataset"]["sha256"]:
        raise ValueError("Historical dataset does not match its known corpus provenance")
    historical_corpus = fingerprint(preserved["corpus"])
    registry, entries, calibration = population_registry(release, legacy, historical_corpus,
                                                         indexes[50]["corpus_fingerprint"])
    selected = select_population(registry, "ai-candidates-250", "exploratory")
    _, _, chunks = load_extraction(release)
    split = split_proposal(entries, chunks, calibration, selected)
    allowed = permitted_ids(split, selected)
    documents = set(indexes[10]["document_ids"])
    smoke = bands(entries, allowed)
    if len(smoke) != 10:
        raise ValueError("Smoke plan requires ten authorized training candidates")
    scope = {"smoke_ids": smoke, "warmup_ids": smoke[:WARMUP_COUNT],
             "common": common_subset(entries, allowed, documents,
                                     {chunk.chunk_id for chunk in chunks if chunk.document_id in documents})}
    jobs = jobs_for(entries, allowed, scope)
    print("Split:", {name: value["actual_count"] for name, value in split["splits"].items()},
          "Common:", scope["common"]["partition_counts"], "Jobs:", len(jobs), flush=True)
    save_once(output / "dataset-population.json", {"registry": registry, "selected": selected})
    save_once(output / "exploratory-split.json", split)
    save_once(output / "query-scope.json", scope)
    plan = {"schema": COLLECTION_SCHEMA, "population": selected["fingerprint"], "split": split["fingerprint"],
            "configurations": {name: list(values) for name, values in SEARCH.items()},
            "indexes": {str(size): file_sha256(index_base / f"corpus-{size}/index-manifest.json")
                        for size in CORPORA},
            "collection_code_sha256": {name: file_sha256(Path(__file__).with_name(name)) for name in
                                       ("phase4d.py", "local_retrieval.py", "exploratory_data.py")},
            "jobs": [asdict(job) for job in jobs]}
    save_once(output / "execution-plan.json", plan)
    return index_base, indexes, entries, scope, jobs, fingerprint(plan)


def check_smoke(observation: dict) -> None:
    method = observation["job"]["strategy"]
    expected = {"dense": (1, 1, 0, 0), "bm25": (0, 0, 1, 0), "hybrid": (1, 1, 1, 1)}[method]
    calls = tuple(observation["calls"][key] for key in ("embedding", "dense", "bm25", "fusion"))
    durations = observation["timings_ns"]
    subtotal = sum(value for key, value in durations.items() if key != "retrieval_wall_ns")
    if (observation["error"] is not None or observation["empty_result"] or calls != expected
            or subtotal > durations["retrieval_wall_ns"]):
        raise RuntimeError(f"Smoke observation failed checks: {observation['job_id']}")


def collect(project: Path, release: Path, output: Path) -> None:
    if (output / "SHA256SUMS.txt").exists():
        check_seal(output)
        raise ValueError("Experiment is already sealed")
    base, indexes, entries, scope, jobs, digest = prepare(project, release, output)
    offline_environment()
    import torch
    torch.set_num_threads(THREADS)
    model, config, _, model_seconds = local_embedder()
    original = read_json(base / "embedding-manifest.json")["configuration"]
    differing = sorted(key for key in original if original[key] != config[key])
    if set(differing) - {"torch_threads", "torch_interop_threads"}:
        raise ValueError("Existing model snapshot/configuration mismatch")
    session = {"started_utc": utc_timestamp(), "indexes": [], "model_init_seconds": model_seconds}
    setup = {"mode": "exploratory", "environment": {"os": platform.platform(), "python": platform.python_version(),
             "hardware": {**hardware_info(), "cuda_available": torch.cuda.is_available(),
                          "cuda_devices": [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]},
             "packages": installed_versions(), "embedding_configuration": config,
             "embedding_nonidentical_archived_configuration_fields": differing},
             "order_seed": ORDER_SEED, "smoke_selection_seed": SMOKE_SEED,
             "repetitions": TIMING_REPETITIONS, "warmup_queries": WARMUP_COUNT,
             "cache_policy": "No ranking or query embedding cache. Reuse only committed jobs on checkpoint resume.",
             "timing_protocol": "Sequential live independent primary top-5 calls. Seeded strategy order per query and repetition.",
             "index_identity": {str(size): {key: indexes[size][key] for key in (
                 "index_version", "paper_count", "chunk_count", "corpus_fingerprint",
                 "chunk_collection_fingerprint", "chroma", "bm25", "hybrid")} for size in CORPORA}}
    save_once(output / "collection-configuration.json", setup)
    git_file = output / "git-at-collection.json"
    if not git_file.exists():
        atomic_json(git_file, run_git(project))
    checkpoint_path = output / "checkpoint.sqlite3"
    smoke_ids = set(scope["smoke_ids"])
    for size in (50, 10, 25):
        selected_jobs = [job for job in jobs if job.corpus == size]
        warmup = [job for job in selected_jobs if job.purpose == "warmup"]
        other = [job for job in selected_jobs if job.purpose != "warmup"]
        with open_index(base / f"corpus-{size}", model, indexes[size]) as (engine, initialization):
            def execute(job):
                entry = entries[job.question_id]
                if job.question_version != entry["question_version"] or job.partition not in {"train", "validation"}:
                    raise ValueError("Execution job version or partition mismatch")
                return engine.execute(job, entry["record"]["question"])

            index_session = {"corpus": size, "initialization_ns": initialization, "resume_warmup": []}
            session["indexes"].append(index_session)
            with connect_checkpoint(checkpoint_path, digest) as checkpoint:
                pending = any(checkpoint.get(job) is None for job in other)
                for job in warmup:
                    observation, reused = checkpoint.collect(job, execute)
                    check_smoke(observation)
                    if reused and pending:
                        replay = execute(job)
                        replay = {**replay, "job": asdict(job), "job_id": job_id(job)}
                        check_smoke(replay)
                        index_session["resume_warmup"].append(replay)
            if size == 50:
                smoke = [job for job in other if job.question_id in smoke_ids
                         and job.purpose in {"ranking", "smoke_timing"}]
                with connect_checkpoint(checkpoint_path, digest) as checkpoint:
                    first, _ = checkpoint.collect(smoke[0], execute)
                    check_smoke(first)
                with connect_checkpoint(checkpoint_path, digest) as checkpoint:
                    replay, reused = checkpoint.collect(smoke[0], lambda _: (_ for _ in ()).throw(
                        RuntimeError("Checkpoint replay unexpectedly executed retrieval")))
                    if not reused or canonical(replay) != canonical(first):
                        raise RuntimeError("Smoke checkpoint replay changed the saved observation")
                    for job in smoke[1:]:
                        observation, _ = checkpoint.collect(job, execute)
                        check_smoke(observation)
                print(f"Smoke passed ({len(smoke)} observations), checkpoint closed/reopened", flush=True)
            with connect_checkpoint(checkpoint_path, digest) as checkpoint:
                for job in other:
                    checkpoint.collect(job, execute)
        print(f"Collected corpus-{size}: {len(selected_jobs)} scheduled observations", flush=True)
    with connect_checkpoint(checkpoint_path, digest) as checkpoint:
        observations = [checkpoint.get(job) for job in jobs]
        if len(observations) != checkpoint.count() or any(item is None for item in observations):
            raise RuntimeError("Checkpoint has missing or unexpected observations")
    atomic_bytes(output / "observations.jsonl", "".join(canonical(item) + "\n" for item in observations).encode())
    atomic_json(output / f"initialization-{uuid4().hex[:10]}.json", session)
    save_once(output / "checkpoint-state.json", {"plan_fingerprint": digest, "planned": len(jobs),
              "completed": len(observations), "smoke_resume": "committed first ranking; reopened; compared bytes; blocked execution"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("collect", "publish"))
    parser.add_argument("--run", type=Path)
    args = parser.parse_args()
    project = Path.cwd()
    release = project / "data/benchmarks/academic-multidomain-v1"
    base = project / "data/experiments/phase4d"
    if args.run:
        output = args.run.resolve()
        if output.parent != base.resolve() or not output.is_dir():
            parser.error("--run must be an existing direct child of data/experiments/phase4d")
    elif args.command == "collect":
        output = base / (utc_timestamp().replace(":", "").replace(".", "") + "-" + uuid4().hex[:10])
        output.mkdir(parents=True)
    else:
        parser.error("publish requires --run")
    print(f"Run: {output}", flush=True)
    if args.command == "collect":
        collect(project, release, output)
    else:
        from app.evaluation.exploratory_report import publish
        publish(project, release, output)


if __name__ == "__main__":
    main()
