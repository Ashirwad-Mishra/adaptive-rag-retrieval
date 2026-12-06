"""Run the predeclared Phase 4E training, held-out-safe validation, and local timing."""

import argparse
from pathlib import Path
import platform
from random import Random
from uuid import uuid4

import joblib

from app.adaptive.query_features import FEATURE_NAMES, FEATURE_SCHEMA, QueryFeatures
from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.exploratory_metrics import UTILITY
from app.evaluation.phase4d import run_git
from app.evaluation.router_models import CV_SEEDS, GRIDS, OBJECTIVE_FIELDS, SEED, fit_comparisons, pick_live
from app.evaluation.router_training_data import ingest, population_manifest
from app.evaluation.run_manifest import hardware_info, installed_versions, utc_timestamp

LIVE_SAMPLE_SEED = 42052
LIVE_ORDER_SEED = 42053
LIVE_REPETITIONS = 3
LIVE_THREADS = 2
UTILITY_MULTIPLIERS = (0.0, 0.5, 1.0, 2.0)


def protocol(inputs) -> dict:
    rng = Random(LIVE_SAMPLE_SEED)
    smoke = set(inputs.scope["warmup_ids"])
    matched = []
    for partition in ("train", "validation"):
        ids = [row["question_id"] for row in inputs.records(partition) if row["question_id"] not in smoke]
        matched.extend(sorted(rng.sample(ids, 10)))
    return {"schema": "phase4e-model-selection-v1", "feature_schema": FEATURE_SCHEMA,
            "feature_names": FEATURE_NAMES, "model_seed": SEED, "allowed_cv_seeds": CV_SEEDS,
            "grids_in_tie_break_order": GRIDS, "utility": UTILITY, "objective_fields": OBJECTIVE_FIELDS,
            "cost_weight_multipliers": UTILITY_MULTIPLIERS,
            "fold_rule": "Largest feasible stratified grouped folds through five, then group-only fallback.",
            "selection": "Training CV only. Lexicographic mean objective, preferred-set accuracy, then grid order.",
            "live_models": "Training-CV winners for quality-first and quality-cost direct models, plus utility ridge.",
            "live_sample_seed": LIVE_SAMPLE_SEED, "live_order_seed": LIVE_ORDER_SEED,
            "live_repetitions": LIVE_REPETITIONS, "live_threads": LIVE_THREADS,
            "live_matched_ids": matched, "warmup_ids": inputs.scope["warmup_ids"],
            "live_outcome_filter": "No quality or timing filters. Fixed matched IDs excluding the separate warmup queries.",
            "validation_exposure": "One Phase 4E comparison of training-CV-selected settings, no re-selection. "
                                   "Phase 4D had already published exploratory validation summaries.",
            "heldout_policy": "All 49 Phase 4D test queries excluded from fitting, scoring, diagnostics and live execution."}


def train(project: Path, run: Path) -> None:
    inputs = ingest(project)
    declaration = protocol(inputs)
    atomic_json(run / "model-selection-protocol.json", declaration)
    train_manifest, validation_manifest = (population_manifest(inputs, scope) for scope in ("train", "validation"))
    atomic_json(run / "training-population.json", train_manifest)
    atomic_json(run / "validation-population.json", validation_manifest)
    atomic_json(run / "training-environment.json", {"started_utc": utc_timestamp(), "parent_run": inputs.parent.name,
                "parent_sha256": inputs.parent_seal, "parent_workload_sha256": inputs.workload_seal,
                "python": platform.python_version(), "os": platform.platform(),
                "hardware": hardware_info(), "dependencies": installed_versions(), "git": run_git(project),
                "selection_code_sha256": {name: file_sha256(Path(__file__).with_name(name)) for name in (
                    "phase4e.py", "router_training_data.py", "router_models.py")}})
    training = inputs.records("train", informative_only=True)
    routers, models, folds = fit_comparisons(training, inputs.groups)
    root = run / "models"
    root.mkdir()
    for name, router in routers.items():
        path = root / (name + ".joblib")
        joblib.dump(router.classifier, path, compress=3)
        loaded = joblib.load(path)
        x = [tuple(row["features"]) for row in training]
        if list(loaded.predict(x)) != list(router.classifier.predict(x)):
            raise ValueError("Serialized estimator predictions differ")
        restored = type(router)(loaded, router.family, router.model_id)
        if any(restored.select(QueryFeatures(values)) != router.select(QueryFeatures(values)) for values in x):
            raise ValueError("Serialized router path predictions differ")
        models[name].update({"model_path": path.relative_to(run).as_posix(),
                             "sha256": file_sha256(path), "descriptor": router.descriptor(),
                             "training_population_fingerprint": train_manifest["fingerprint"],
                             "serialization_check": "Verified all 95 informative training decisions"})
    atomic_json(run / "model-descriptors.json", models)
    atomic_json(run / "cross-validation-folds.json", folds)
    atomic_json(run / "live-selection.json", pick_live(models))
    print(f"Trained and verified {len(models)} exploratory artifacts using {len(training)} informative rows", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("train", "evaluate", "seal"))
    parser.add_argument("--run", type=Path)
    args = parser.parse_args()
    project = Path.cwd()
    base = project / "data/experiments/phase4e"
    if args.command == "train" and args.run is None:
        name = utc_timestamp().replace(":", "").replace(".", "") + "-" + uuid4().hex[:10]
        run = base / name
        run.mkdir(parents=True)
    elif args.command != "train" and args.run is not None:
        run = args.run.resolve()
        if run.parent != base.resolve() or not run.is_dir():
            parser.error("--run must be an existing direct child of data/experiments/phase4e")
    else:
        parser.error("train creates a unique run; evaluate and seal require --run")
    print(f"Run: {run}", flush=True)
    if (run / "SHA256SUMS.txt").exists():
        check_seal(run)
        raise ValueError("Run is already sealed")
    if args.command == "train":
        train(project, run)
    else:
        from app.evaluation.router_phase4e_report import evaluate, finish
        if args.command == "evaluate":
            evaluate(project, run)
        else:
            finish(project, run)


if __name__ == "__main__":
    main()
