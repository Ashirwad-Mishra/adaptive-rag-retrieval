"""Publication summaries of final local runs and the saved live pilot."""

from collections import Counter
from pathlib import Path
import os
import subprocess

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.e2e_metrics import score_answer
from app.evaluation.exploratory_report import write_table


def local_memory():
    if os.name != "nt":
        return None
    from ctypes import Structure, byref, c_uint32, c_uint64, sizeof, windll

    class Memory(Structure):
        _fields_ = [("length", c_uint32), ("load", c_uint32)] + [
            (name, c_uint64) for name in ("physical", "available", "page", "page_free",
                                         "virtual", "virtual_free", "extended")
        ]

    status = Memory()
    status.length = sizeof(status)
    if windll.kernel32.GlobalMemoryStatusEx(byref(status)):
        return {"physical_bytes": status.physical, "available_bytes_at_inventory": status.available}
    return None


def semantic_inventory(project, run):
    home = Path.home()
    model_folders = (Path(os.environ.get("HF_HUB_CACHE") or home / ".cache/huggingface/hub"),
                     home / ".lmstudio/models", home / ".cache/lm-studio/models",
                     home / ".cache/llama.cpp", home / ".cache/modelscope/hub")
    weights = []
    for directory in model_folders:
        if directory.is_dir():
            weights.extend(str(p.relative_to(directory)) for p in directory.rglob("*")
                           if p.is_file() and p.suffix in {".gguf", ".safetensors", ".bin"}
                           and p.stat().st_size > 100000000)
    ollama = Path(os.environ.get("OLLAMA_MODELS") or home / ".ollama/models")
    manifests = [p.relative_to(ollama / "manifests").as_posix() for p in (ollama / "manifests").rglob("*")
                 if p.is_file()]
    blob_sizes = [p.stat().st_size for p in (ollama / "blobs").glob("*") if p.is_file()]
    import torch

    gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                         capture_output=True, text=True, timeout=10, check=False).stdout.strip() if os.name == "nt" else ""
    source = next((project / "data/experiments/phase4f3b").glob("groq-micro*/per-job-observations.json"))
    rows = read_json(source)["rows"]
    diagnostics = []
    for row in rows:
        citations = row.get("candidate_citation_audit") or {}
        diagnostics.append({"system": row["system"], "question_id": row["question_id"],
                            "status": row["response"]["status"], "audit_present": bool(citations),
                            "citation_ids_valid": citations.get("valid"), "citation_ids_total": citations.get("total"),
                            "assessment_outputs": len(row["assessment"]),
                            "assessment_errors": sum(a["state"] == "assessment_error" for a in row["assessment"]),
                            **score_answer(row)["deterministic"], "semantic_judgment": None})
    write_table(run / "archived-pilot-structural-checks.csv", diagnostics)
    status = {
        "state": "blocked_no_verified_offline_generative_judge", "logical_cpus": os.cpu_count(),
        "memory": local_memory(), "nvidia_gpu_and_vram": gpu or None, "torch_cuda_available": torch.cuda.is_available(),
        "inspected_model_cache_locations": [str(p) for p in model_folders],
        "large_candidate_weight_paths": sorted(weights),
        "huggingface_cache_model_names": sorted(p.name for p in model_folders[0].glob("models--*")),
        "ollama_manifests": sorted(manifests), "ollama_blob_count": len(blob_sizes),
        "ollama_blob_bytes": sum(blob_sizes), "judge_attempts": 0, "semantic_judgments": 0,
        "pilot_source_sha256": file_sha256(source), "pilot_jobs": len(rows),
        "pilot_status_counts": dict(Counter(r["status"] for r in diagnostics)),
        "pilot_assessment_outputs": sum(r["assessment_outputs"] for r in diagnostics),
        "pilot_assessment_errors": sum(r["assessment_errors"] for r in diagnostics),
        "valid_citation_ids": sum(r["citation_ids_valid"] or 0 for r in diagnostics),
        "total_citation_ids": sum(r["citation_ids_total"] or 0 for r in diagnostics),
        "pilot_deduplicated_answer_units": 13, "pilot_deduplicated_assessment_units": 7,
    }
    atomic_json(run / "automated-semantic-evaluation.json", status)
    return status


def table_row(cells):
    return "| " + " | ".join(map(str, cells)) + " |"


def publish_findings(project, run, outcomes, fixed, flagged):
    def fmt(value):
        return "—" if value is None else f"{value:.4f}"

    ablations = []
    baseline = {row["method"]: row for row in fixed}
    policies = {row["policy"]: row for row in outcomes["escalation"]}
    for label, left, right in (
        ("Query-only routing vs reproduced original", "query_only_rr_ridge", "original_retrieval_aware"),
        ("Query-only vs matched retrieval-aware ridge", "query_only_rr_ridge", "matched_ridge_retrieval"),
        ("Query-only routing vs fixed BM25", "query_only_rr_ridge", "fixed_bm25"),
    ):
        a, b = baseline[left], baseline[right]
        ablations.append({"ablation": label, "n": a["scored"], "metric": "MRR@5", "delta": a["mrr5"] - b["mrr5"],
                          "backend_call_delta": a["backend_calls"] - b["backend_calls"], "scope": "eligible held-out"})
    for label, left, right in (
        ("Lexical assessment only", "ridge_lexical_assessment_only", "ridge_no_escalation"),
        ("Lexical-guided expansion", "ridge_lexical_guided", "ridge_no_escalation"),
        ("Unconditional expansion", "ridge_unconditional", "ridge_no_escalation"),
    ):
        a, b = policies[left], policies[right]
        ablations.append({"ablation": label, "n": a["scored"], "metric": "complete supplied group",
                          "delta": a["final_complete"] - b["final_complete"],
                          "backend_call_delta": a["mean_backend_calls"] - b["mean_backend_calls"],
                          "scope": "eligible held-out"})
    packed = {row["profile"]: row for row in outcomes["packing_ablation"]}
    if packed:
        sticky = packed["sticky-diversity-v2"]
        original = next(row for key, row in packed.items() if key != "sticky-diversity-v2")
        ablations.append({"ablation": "Sticky vs original context packing", "n": sticky["matched_queries"],
                          "metric": "complete supplied group",
                          "delta": (sticky["final_complete_count"] - original["final_complete_count"]) / sticky["matched_queries"],
                          "backend_call_delta": 0, "scope": "matched offline holdout replay"})
    pilot = next((project / "data/experiments/phase4f3c").glob("*/preparation-report.md"))
    ablations.extend([
        {"ablation": "Strict versus non-strict abstention", "n": 1,
         "metric": "Generation calls avoided on identical final context", "delta": 1,
         "scope": "archived matched two-question training pilot; only affected question"},
        {"ablation": "Semantic assessment and escalation", "n": 0,
         "metric": "Human or model-assisted semantic sufficiency", "delta": None,
         "scope": "blocked: no verified offline generative judge; expanded dispatch unapproved"},
    ])
    write_table(run / "ablations.csv", ablations)
    atomic_json(run / "ablations.json", ablations)
    top = sorted(fixed, key=lambda r: r["mrr5"], reverse=True)
    stats = outcomes["statistics"]
    coverage = policies["ridge_lexical_guided"]
    resource = outcomes["resources"]
    sem = outcomes["semantics"]
    lines = [
        "# Final automated research results", "",
        "## RQ1 · Does query-aware routing improve retrieval and cost?", "",
        "All 49 archived IDs ran through all executable arms. The comparison below uses the same "
        f"{fixed[0]['scored']} eligible IDs for quality and timing. The full 49-ID cost rows are in the CSV.", "",
        table_row(("Method", "Hit@1", "Hit@5", "P@5", "R@5", "MRR@5", "nDCG@5", "Complete group", "Calls", "Median ms", "p95 ms")),
        table_row(("---",) * 11),
    ]
    for row in fixed:
        fields = ("hit1", "hit5", "precision5", "recall5", "mrr5", "ndcg5", "complete_group",
                  "backend_calls", "median_ms", "p95_ms")
        lines.append(table_row((row["method"], *(fmt(row[k]) for k in fields))))
    lines.extend(["", f"Highest executable MRR@5: **{next(r['method'] for r in top if r['method'] != 'oracle_rr')}**. "
                  f"All-strategy misses: **{fixed[0]['all_strategy_misses']}/{fixed[0]['scored']}**. "
                  "Misses remain in retrieval metrics and are excluded from route-accuracy and regret denominators.", "",
                  table_row(("Prespecified comparison", "Δ MRR@5", "95% paired CI",
                             "Component sign-flip p", "Holm p", "Components")), table_row(("---",) * 6)])
    for row in stats[:3]:
        ci = row["bootstrap_95_ci"]
        bound = f"[{fmt(ci[0])}, {fmt(ci[1])}]" if ci else "—"
        lines.append(table_row((row["contrast"], fmt(row["mean_difference"]), bound, fmt(row["p_value"]),
                               fmt(row["holm_adjusted_p"]), row["groups"])))
    ridge = baseline["query_only_rr_ridge"]
    old = baseline["original_retrieval_aware"]
    lines.extend(["", f"Ridge initial wall time was **{fmt(ridge['median_ms'])} ms** median versus "
                  f"**{fmt(old['median_ms'])} ms** for the original. Ridge used **{fmt(ridge['backend_calls'])}** "
                  f"versus **{fmt(old['backend_calls'])}** calls. "
                  f"Ridge selected Dense/BM25/hybrid {ridge['dense_selected']}/{ridge['bm25_selected']}/{ridge['hybrid_selected']}.",
                  "", "The predeclared quality conclusions follow the Holm-adjusted test. Cost observations apply to the "
                  "matched local CPU runs. Training supervision differs between the original and primary router.", "",
                  "## RQ2 · Does the evidence policy improve coverage?", "",
                  table_row(("Policy", "Eligible", "Initial complete", "Final complete", "Recovered",
                             "Escalated", "Added calls", "Median total ms")), table_row(("---",) * 8)])
    for row in policies.values():
        lines.append(table_row((row["policy"], row["scored"], fmt(row["initial_complete"]), fmt(row["final_complete"]),
                               row["complete_recoveries"], row["escalated_scored"], fmt(row["mean_added_backend_calls"]),
                               fmt(row["median_total_ms"]))))
    step = stats[-1]
    lines.extend(["", f"Lexical guidance recovered **{coverage['complete_recoveries']}/"
                  f"{coverage['incomplete_initial_count']}** initially incomplete contexts. "
                  f"The paired coverage change was **{fmt(step['mean_difference'])}** (component sign-flip p={fmt(step['p_value'])}). "
                  "The oracle is a prefix diagnostic over observed unconditional retrieval. Packing results compare identical rankings; they measure coverage, not answer quality.",
                  "", "## RQ3 · Are generated answers and assessor decisions semantically sound?", "",
                  f"The archived two-question training pilot has {sem['pilot_jobs']} outputs, "
                  f"{sem['pilot_assessment_outputs']} assessments and structural citation-ID validity "
                  f"{sem['valid_citation_ids']}/{sem['total_citation_ids']}. "
                  "No offline generative judge was verified. Semantic accuracy, citation entailment, sufficiency calibration "
                  "and reliability of abstention remain unsupported. The expanded 64-job plan has no new dispatch.",
                  "", f"The matched pilot strict-abstention comparison avoided one generation on a shared final context. "
                  f"See the original **{pilot.parent.name}** diagnostic preparation report for the measured token difference and scope.",
                  "", "## Threats to validity", "",
                  f"Draft benchmark relevance is incomplete and human-unverified. {len(flagged)} eligible questions received "
                  "literal audit flags; flagged and unflagged results are separate sensitivity rows. "
                  "Fixed-corpus isolation does not establish unseen-document or domain generalization. The primary router "
                  "was selected on previously observed validation data. The semantic pilot is a purposive training sample.",
                  "", "## Reproduction and resource use", "",
                  "Run from rag-service using the existing environment.",
                  "", "```powershell",
                  r".\.venv\Scripts\python.exe -B -m app.evaluation.final_research data/experiments/final-research/<new-run>",
                  "```", "",
                  f"Local collection used {resource['threads']} Torch threads, {resource['wall_seconds_through_collection']:.2f} s wall "
                  f"and {resource['process_cpu_seconds_through_collection']:.2f} s process CPU through collection. "
                  "No provider attempts, API tokens, charges or new training. Energy was not measured.", ""])
    atomic_bytes(run / "research-findings.md", "\n".join(lines).encode("utf-8"))
