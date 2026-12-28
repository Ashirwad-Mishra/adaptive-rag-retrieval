"""Run the sealed, local-only final research holdout in a separate checkpoint."""

from argparse import ArgumentParser
from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
import platform
from random import Random
import sqlite3
from time import perf_counter_ns, process_time

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.embeddings_local import local_embedder, offline_environment
from app.benchmark_data.expansion import check_seal, seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.schema import read_json
from app.evaluation.collapse_models import decisions
from app.evaluation.context_packing_study import reconstruct, replay_profile
from app.evaluation.escalation_study_metrics import gold_groups
from app.evaluation.escalation_study_runtime import BackendRecorder, BlockedGenerator, RetrievalOnlyPipeline, StudyLadder
from app.evaluation.final_research_audit import INDEX, RIDGE_COMPARATOR, benchmark_audit, verified_inputs
from app.evaluation.local_retrieval import canonical, open_index
from app.evaluation.phase4f1 import make_backends
from app.evaluation.retrieval_aware_comparator import RetrievalAwareComparator, validate_original_calls
from app.evaluation.router_live import check_backend_counts, controls, load_models
from app.evaluation.run_manifest import hardware_info, installed_versions, utc_timestamp
from app.adaptive.features import feature_vector
from app.rag.context_policies_v2 import ORIGINAL
from app.rag.escalation import NoEscalation
from app.rag.query_routed import QueryRoutedRetrieval, RetrievalBackends
from app.rag.sufficiency import AlwaysInsufficient, AlwaysSufficient, LexicalHeuristic
from app.research_config import HYBRID_BM25_K, HYBRID_DENSE_K, RETRIEVAL_K

ROOT = Path("data/experiments/final-research")
PREPARED = Path("docs/final-research/phase-2/protocol-amendment.md")
FIXED = ("fixed_dense", "fixed_bm25", "fixed_hybrid")
PRIMARY = "query_only_rr_ridge"
ARMS = FIXED + ("original_retrieval_aware", "query_only_tree", PRIMARY,
                "query_only_cost_aware", "matched_ridge_retrieval")
POLICIES = ("fixed_dense_k5", "fixed_bm25_k5", "fixed_hybrid_k5", "ridge_no_escalation",
            "ridge_lexical_assessment_only", "ridge_unconditional", "ridge_lexical_guided")


def job_plan(ids, warm, repetitions, order_seed):
    plan = []
    for stage, methods, repeat, seed in (("initial", ARMS, repetitions, order_seed),
                                         ("escalation", POLICIES, 1, 42091)):
        rng = Random(seed)
        for repetition in range(-1, repeat):
            cohort = list(warm if repetition == -1 else ids)
            rng.shuffle(cohort)
            for qid in cohort:
                order = sorted(methods)
                rng.shuffle(order)
                plan.extend((stage, repetition, qid, arm) for arm in order)
    return plan


class Ledger:
    def __init__(self, db, plan, entries, partitions, cohort, warm, binding):
        self.db = db
        self.plan = set(plan)
        self.entries = entries
        expected = set(cohort)
        if len(expected) != 49 or expected & set(warm) or any(partitions[i] != "train" for i in warm):
            raise ValueError("Invalid warmup or held-out cohort")
        for stage, repetition, qid, arm in plan:
            if (qid not in (warm if repetition < 0 else expected)
                    or partitions[qid] != ("train" if repetition < 0 else "test")
                    or arm not in (ARMS if stage == "initial" else POLICIES)):
                raise ValueError("Unapproved job in final experimental plan")
        if len(self.plan) != len(plan):
            raise ValueError("Duplicate checkpoint slot")
        digest = fingerprint([binding, [[*slot, entries[slot[2]]["question_version"]] for slot in plan]])
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS plan (id INTEGER PRIMARY KEY CHECK(id=1), sha TEXT)")
            db.execute("INSERT OR IGNORE INTO plan VALUES (1, ?)", (digest,))
            db.execute("CREATE TABLE IF NOT EXISTS results (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        if db.execute("SELECT sha FROM plan WHERE id=1").fetchone() != (digest,):
            raise ValueError("Held-out checkpoint plan does not match the frozen execution")

    def collect(self, slot, execute):
        if slot not in self.plan:
            raise ValueError("Held-out slot is outside the approved plan")
        key = fingerprint(slot)
        stage, repeat, qid, arm = slot
        meta = dict(stage=stage, repetition=repeat, question_id=qid, arm=arm,
                    question_version=self.entries[qid]["question_version"])
        self.db.execute("BEGIN IMMEDIATE")
        with self.db:
            existing = self.db.execute("SELECT payload FROM results WHERE id=?", (key,)).fetchone()
            if existing:
                row = json.loads(existing[0])
                if any(row.get(k) != v for k, v in meta.items()):
                    raise ValueError("Checkpoint payload does not match the requested slot")
                return row, True
            started = perf_counter_ns()
            result = execute(self.entries[qid]["record"]["question"])
            row = {**result, **meta, "slot_wall_ns": perf_counter_ns() - started}
            self.db.execute("INSERT INTO results VALUES (?, ?)", (key, canonical(row)))
            return row, False


class RidgeDecision:
    """Adapt the archived Phase 4F.1B estimator to the same scored retrieval path."""

    def __init__(self, fitted):
        self.fitted = fitted

    def predict_one(self, features):
        return decisions(self.fitted.score([feature_vector(features)]))[0]


def load_runners(project, freeze, backends):
    from joblib import load

    models = freeze["model_artifacts"]
    primary = freeze["primary_router"]
    phase_e = (project / primary["artifact"]).parent.parent
    descriptors = read_json(phase_e / "model-descriptors.json")
    ident = primary["id"]
    ridge = load_models(phase_e, {ident: descriptors[ident]}, primary["training_population_fingerprint"])[ident]
    fixed = controls()
    routers = {name: fixed[name] for name in FIXED}
    routers[PRIMARY] = ridge
    for key in ("query_only_tree", "query_only_cost_aware"):
        parent = (project / models[key]["artifact"]).parent.parent
        wrapper = read_json(parent / "model-descriptors.json")[key]
        source_id = wrapper["source_id"]
        routers[key] = load_models(phase_e, {source_id: descriptors[source_id]},
                                   primary["training_population_fingerprint"])[source_id]
    runtime = RetrievalBackends(backends.dense, backends.bm25, backends.fuse, HYBRID_DENSE_K, HYBRID_BM25_K)
    runners = {name: QueryRoutedRetrieval(router, runtime) for name, router in routers.items()}
    original = load(project / models["original_retrieval_aware"]["artifact"])
    monitored = {
        "original_retrieval_aware": RetrievalAwareComparator(backends, original),
        "matched_ridge_retrieval": RetrievalAwareComparator(backends, RidgeDecision(load(project / RIDGE_COMPARATOR))),
    }
    return runners, monitored, runtime, ridge


def initial_result(runners, monitored, name, query):
    if name in monitored:
        row = monitored[name].run(query)
        validate_original_calls(row["strategy"], row["operations"])
        return {key: row[key] for key in ("strategy", "dense_calls", "bm25_calls", "timings_ns",
                                          "ranked_chunk_ids", "operations")}
    row = runners[name].run(query, k=RETRIEVAL_K)
    counts = row.initial_accounting
    strategy = row.evidence.strategy.value
    check_backend_counts(strategy, counts.dense_calls, counts.bm25_calls)
    return {"strategy": strategy, "dense_calls": counts.dense_calls, "bm25_calls": counts.bm25_calls,
            "timings_ns": asdict(row.timings), "operations": [asdict(op) for op in counts.operations],
            "ranked_chunk_ids": [hit.document.metadata["chunk_id"] for hit in row.evidence.items]}


def escalation_result(runtime, ridge, name, query):
    fixed = controls()
    arms = dict(zip(POLICIES, (
        (fixed["fixed_dense"], AlwaysSufficient(), NoEscalation()),
        (fixed["fixed_bm25"], AlwaysSufficient(), NoEscalation()),
        (fixed["fixed_hybrid"], AlwaysSufficient(), NoEscalation()),
        (ridge, AlwaysSufficient(), NoEscalation()),
        (ridge, LexicalHeuristic(), NoEscalation()),
        (ridge, AlwaysInsufficient(), StudyLadder()),
        (ridge, LexicalHeuristic(), StudyLadder(lexical_gate=True)),
    ), strict=True))
    router, assessor, policy = arms[name]
    observer = BackendRecorder(runtime)
    runner = RetrievalOnlyPipeline(QueryRoutedRetrieval(router, observer.backends()),
                                   assessor, policy, BlockedGenerator())
    return runner.run_observed(query, observer)


def execute_slot(slot, query, entries, runners, monitored, runtime, ridge, documents):
    stage, repeat, qid, name = slot
    if stage == "initial":
        return initial_result(runners, monitored, name, query)
    row = escalation_result(runtime, ridge, name, query)
    if name == "ridge_unconditional" and repeat >= 0 and row["rounds"]:
        trace = row["rounds"]
        ranks = reconstruct(row, documents)
        groups = gold_groups(entries[qid])
        row["packing_replay"] = {profile: replay_profile(profile, ranks, trace, groups)
                                 for profile in (ORIGINAL, "sticky-diversity-v2")}
    return row


def persist_once(path, payload):
    if path.exists() and read_json(path) != payload:
        raise ValueError(f"Resumed run would change sealed preparation: {path.name}")
    if not path.exists():
        atomic_json(path, payload)


def execute(project, run):
    from app.evaluation.final_research_report import report

    wall = perf_counter_ns()
    cpu = process_time()
    freeze, split, entries, ids, partitions = verified_inputs(project)
    audit = benchmark_audit(project, split, entries, ids, partitions)
    persist_once(run / "benchmark-quality-audit.json", audit)
    amendment = project / PREPARED
    statement = amendment.read_text(encoding="utf-8")
    if "Phase 2 protocol amendment" not in statement:
        raise ValueError("Dated protocol amendment is required")
    f1 = (project / freeze["model_artifacts"]["original_retrieval_aware"]["artifact"]).parent.parent
    timing = read_json(f1 / "follow-up-protocol.json")
    warm = timing["warmup_ids"]
    plan = job_plan(ids, warm, timing["repetitions"], timing["new_order_seed"])
    files = [amendment, Path(__file__), Path(__file__).with_name("final_research_audit.py"),
             Path(__file__).with_name("final_research_report.py"),
             Path(__file__).with_name("final_research_findings.py"), project / RIDGE_COMPARATOR]
    binding = {"benchmark_audit_sha256": file_sha256(run / "benchmark-quality-audit.json"),
               "input_sha256": {p.relative_to(project).as_posix(): file_sha256(p) for p in files},
               "slots": len(plan), "warmup_ids": warm, "sealed_utc": None}
    plan_path = run / "execution-plan.json"
    if plan_path.exists():
        binding["sealed_utc"] = read_json(plan_path)["sealed_utc"]
    else:
        binding["sealed_utc"] = utc_timestamp()
    persist_once(plan_path, binding)
    print(f"Protocol and audit locked. {sum(r['eligible'] for r in audit['rows'])} eligible; {len(plan)} slots.", flush=True)
    offline_environment()
    import torch

    torch.set_num_threads(timing["threads"])
    model, config, _, model_init = local_embedder()
    folder = project / INDEX
    archived = read_json(folder.parent / "embedding-manifest.json")["configuration"]
    changes = {key for key in archived if archived[key] != config[key]}
    if changes - {"torch_threads", "torch_interop_threads"}:
        raise ValueError("Cached embedder differs from the archived configuration")
    rows = []
    reused = 0
    with (open_index(folder, model, read_json(folder / "index-manifest.json")) as (engine, init_ns),
          closing(sqlite3.connect(run / "checkpoint.sqlite3")) as db):
        db.execute("PRAGMA synchronous=FULL")
        ledger = Ledger(db, plan, entries, partitions, ids, warm, binding)
        runners, monitored, runtime, ridge = load_runners(project, freeze, make_backends(engine, model))
        for i, slot in enumerate(plan, 1):
            def invoke(query):
                return execute_slot(slot, query, entries, runners, monitored, runtime, ridge, engine.documents)

            row, exists = ledger.collect(slot, invoke)
            rows.append(row)
            reused += exists
            if i % 100 == 0 or i == len(plan):
                print(f"Completed {i}/{len(plan)} slots ({reused} checkpoint replays).", flush=True)
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Final checkpoint integrity check failed")
        documents = dict(engine.documents)
    verified_inputs(project)
    resources = {"wall_seconds_through_collection": (perf_counter_ns() - wall) / 1e9,
                 "process_cpu_seconds_through_collection": process_time() - cpu, "reused_checkpoint_slots": reused,
                 "model_init_seconds": model_init, "index_init_seconds": init_ns / 1e9,
                 "hardware": hardware_info(), "python": platform.python_version(), "os": platform.platform(),
                 "threads": timing["threads"], "embedding_configuration": config,
                 "versions": installed_versions(), "api_attempts": 0, "provider_tokens": 0,
                 "provider_expenditure_inr": 0, "measured_energy": None}
    report(project, run, audit, rows, documents, entries, resources)
    seal(run)
    check_seal(run)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="A new or resumable child directory under data/experiments/final-research")
    args = parser.parse_args()
    project = Path.cwd()
    run = args.run.resolve()
    if run.parent != (project / ROOT).resolve():
        parser.error("Select a child of the dedicated final research output directory")
    if (run / "SHA256SUMS.txt").exists():
        check_seal(run)
        parser.error("This run is already complete and sealed")
    run.mkdir(parents=True, exist_ok=True)
    execute(project, run)


if __name__ == "__main__":
    main()
