"""Run the quota-free Phase 4F.1B collapse investigation."""

import argparse
from dataclasses import asdict
from pathlib import Path
import platform
from uuid import uuid4

import joblib
import numpy as np

from app.adaptive.features import FEATURE_NAMES as AWARE_NAMES, feature_vector
from app.adaptive.query_features import FEATURE_NAMES
from app.adaptive.query_features_v2 import CONFIG, FEATURE_NAMES_V2, SCHEMA_V2
from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.schema import read_json
from app.evaluation.collapse_models import CANDIDATES, SEED, all_models, common_folds, model_values, shortlist
from app.evaluation.exploratory_metrics import UTILITY
from app.evaluation.phase4d import run_git
from app.evaluation.phase4f1 import PARENT as PHASE4E
from app.evaluation.router_training_data import ingest, lines, population_manifest
from app.evaluation.run_manifest import hardware_info, installed_versions, utc_timestamp

PHASE4F1 = "2026-12-06T074601109781+0000-6750bc1d68"
ORDER_SEED = 42081
TRAINING_SOURCE = ("phase4f1b.py", "collapse_models.py")


def parents(project: Path) -> tuple[Path, Path]:
    base = project / "data/experiments"
    f1 = base / "phase4f1" / PHASE4F1
    e = base / "phase4e" / PHASE4E
    check_seal(f1)
    check_seal(e)
    if read_json(f1 / "run-manifest.json")["phase4e_parent_seal_sha256"] != file_sha256(e / "SHA256SUMS.txt"):
        raise ValueError("The Phase 4F.1 run belongs to a different Phase 4E seal")
    return f1, e


def aware_inputs(inputs, f1: Path) -> tuple[dict, dict, dict]:
    aware, labels, original = {}, {}, {}
    for path, partition in (("original-training-features.jsonl", "train"),
                            ("original-validation-executions.jsonl", "validation")):
        rows = lines(f1 / path)
        expected = {row["question_id"]: row["question_version"] for row in inputs.records(partition)}
        if len(rows) != len(expected) or {row["question_id"] for row in rows} != expected.keys():
            raise ValueError("Historical comparator rows have an unexpected partition")
        for row in rows:
            qid = row["question_id"]
            if row["partition"] != partition or row["question_version"] != expected[qid]:
                raise ValueError("Retrieval-aware feature version differs")
            aware[qid] = feature_vector(row["features"])
            if partition == "train":
                labels[qid] = row["historical_label"]
            else:
                original[qid] = row
    return aware, labels, original


def schema_manifest() -> dict:
    return {"query-only-v1": FEATURE_NAMES, SCHEMA_V2: {"numeric_order": FEATURE_NAMES_V2,
            "v2_numeric": "numeric-only ablation", "v2_tfidf": {
                "block_order": ["standardized_numeric", "word_tfidf", "character_tfidf"],
                "tfidf_settings": CONFIG, "default_tf_normalization": "l2 per block",
                "vocabulary_scope": "fold training rows; final fit uses training only"}},
            "retrieval_aware_matched_control": AWARE_NAMES,
            "semantic_query_embeddings": "Considered and deferred to isolate lexical representation. "
                                         "Dense retrieval embedding runs are timed separately; no router shares embedding state."}


def declaration(f1: Path, e: Path) -> dict:
    source = read_json(f1 / "follow-up-protocol.json")
    return {"schema": "phase4f1b-training-protocol-v1", "parent_f1_seal": file_sha256(f1 / "SHA256SUMS.txt"),
            "parent_e_seal": file_sha256(e / "SHA256SUMS.txt"), "candidates": {k: asdict(v) for k, v in CANDIDATES.items()},
            "fold_seed_start": SEED, "fold_strategy": "Shared grouped folds, try stratification up to 5. "
            "All-miss stratum is for stratification only, with no preferred action labels.",
            "quality_selection": ["mean_rr", "mean_complete", "mean_nominal_utility", "fewer_calls"],
            "utility_selection": ["mean_nominal_utility", "mean_rr", "mean_complete", "fewer_calls"],
            "grid_selection": "Utility order for direct or decomposed utility learners; quality order otherwise. "
                              "Exact ties use earlier grid index; shortlist ties use lexicographic candidate ID.",
            "shortlist_size_max": 2, "feature_profiles": schema_manifest(), "utility_weights": UTILITY,
            "fit_scope": "95 informative except three utility regressors use all 138. Selection scores all 138 OOF.",
            "selection_quotas": None, "validation_exposure": "Prior Phases 4D through 4F.1 exposed validation."
            " New shortlist is locked from training CV before scoring validation; no post-validation reselection.",
            "timing_ids": source["matched_ids"], "warmup_ids": source["warmup_ids"],
            "repetitions": source["repetitions"], "threads": source["threads"], "live_order_seed": ORDER_SEED,
            "guards": {"concentration_fraction": 0.95, "unique_opportunity_n": 3, "prediction_mean_bias": 0.05,
                       "strategy_specific_mean_regret": 0.25}}


def train(project: Path, run: Path) -> None:
    f1, e = parents(project)
    inputs = ingest(project)
    rules = declaration(f1, e)
    atomic_json(run / "model-selection-protocol.json", rules)
    training = inputs.records("train")
    manifest = population_manifest(inputs, "train")
    atomic_json(run / "training-population.json", manifest)
    atomic_json(run / "validation-population.json", population_manifest(inputs, "validation"))
    text = {qid: inputs.entries[qid]["record"]["question"] for qid in inputs.examples}
    aware, labels, _ = aware_inputs(inputs, f1)
    folds, configuration = common_folds(training, inputs.groups)
    fitted, comparison = all_models(training, folds, text, aware, labels)
    configuration["folds"] = [{"fit": [training[i]["question_id"] for i in fit],
                               "score": [training[i]["question_id"] for i in score]} for fit, score in folds]
    model_dir = run / "models"
    model_dir.mkdir()
    for name, model in fitted.items():
        path = model_dir / (name + ".joblib")
        joblib.dump(model, path, compress=3)
        restored = joblib.load(path)
        values = model_values(training, CANDIDATES[name].profile, text, aware)
        if not np.allclose(restored.score(values), model.score(values), rtol=0, atol=1e-12):
            raise ValueError("Model score serialization changed predictions")
        comparison[name].update({"artifact": path.relative_to(run).as_posix(), "sha256": file_sha256(path),
                                 "population_fingerprint": manifest["fingerprint"],
                                 "feature_profile": CANDIDATES[name].profile,
                                 "tfidf_vocabularies": {key: {"size": len(vec.vocabulary_),
                                                              "vocabulary_sha256": fingerprint({
                                                                  token: int(index) for token, index in vec.vocabulary_.items()})}
                                                        for key, vec in model.representation.vectorizers.items()}})
    atomic_json(run / "fold-assignments.json", configuration)
    atomic_json(run / "candidate-cross-validation.json", comparison)
    atomic_json(run / "shortlist.json", shortlist(comparison))
    atomic_json(run / "training-environment.json", {"created_utc": utc_timestamp(), "git": run_git(project),
                "os": platform.platform(), "python": platform.python_version(), "hardware": hardware_info(),
                "dependencies": installed_versions(),
                "sources_sha256": {name: file_sha256(Path(__file__).with_name(name)) for name in TRAINING_SOURCE},
                "representation_sha256": file_sha256(project / "app/adaptive/query_features_v2.py")})
    print(f"Locked {configuration['n']} grouped folds and shortlist {shortlist(comparison)}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("train", "evaluate", "seal"))
    parser.add_argument("--run", type=Path)
    args = parser.parse_args()
    project = Path.cwd()
    root = project / "data/experiments/phase4f1b"
    if args.command == "train" and args.run is None:
        label = utc_timestamp().replace(":", "").replace(".", "") + "-" + uuid4().hex[:10]
        run = root / label
        run.mkdir(parents=True)
    elif args.command != "train" and args.run is not None:
        run = args.run.resolve()
        if run.parent != root.resolve() or not run.is_dir():
            parser.error("Select an existing Phase 4F.1B run")
    else:
        parser.error("train creates a unique run; evaluate and seal require --run")
    print(f"Run: {run}", flush=True)
    if (run / "SHA256SUMS.txt").exists():
        check_seal(run)
        raise ValueError("Experiment already sealed")
    if args.command == "train":
        train(project, run)
    else:
        from app.evaluation.collapse_report import evaluate, finish
        if args.command == "evaluate":
            evaluate(project, run)
        else:
            finish(project, run)


if __name__ == "__main__":
    main()
