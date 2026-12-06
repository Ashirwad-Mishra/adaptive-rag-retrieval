"""Authorized two-question Groq micro-pilot with exact request clearance."""

from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import re
import runpy
import sys
from time import monotonic, perf_counter_ns, sleep, time

from dotenv import dotenv_values
import httpx
import joblib

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.embeddings_local import local_embedder, offline_environment
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint, text_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.e2e_prepared import ASSESS_PROMPT, ASSESS_TEXT, GENERATE_PROMPT, GENERATE_TEXT, PreparedRunner, Question, RunConfig, SYSTEMS
from app.evaluation.future_e2e_batch import ObservableOriginal
from app.evaluation.groq_receipt_guard import POLICY_VERSION
from app.evaluation.local_retrieval import open_index
from app.evaluation.phase4f1 import make_backends
from app.evaluation.phase4f1b import parents
from app.evaluation.provider_checkpoint import Budget, CheckpointBlocked, DefinitelyNotSent, ModelSettings, open_checkpoint
from app.evaluation.router_live import load_models
from app.evaluation.router_training_data import guarded_partition, ingest, population_manifest
from app.rag.evidence_context import ContextLimits, json_data
from app.rag.query_routed import RetrievalBackends
from app.research_config import HYBRID_BM25_K, HYBRID_DENSE_K


ROOT = Path("data/experiments/phase4f3b")
APPROVAL_PARENT = ROOT / "groq-assessment-clearance-2026-12-06T123352582266+0000-b743aac518"
TRANSPORT_PARENT = ROOT / "groq-synthetic-v2-2026-12-06T122138073172+0000-b491df8cba"
RPM = 30
TPM = 8000


def load_approval():
    assert len(check_seal(APPROVAL_PARENT)) == 11
    assert len(check_seal(TRANSPORT_PARENT)) == 11
    contract = read_json(APPROVAL_PARENT / "micro-pilot-execution-manifest.json")
    screen_path = APPROVAL_PARENT / "licensing-screening.json"
    exact_path = APPROVAL_PARENT / "local-review-evidence.json"
    assert file_sha256(screen_path) == contract["provenance"]["screening_sha256"]
    assert file_sha256(exact_path) == contract["provenance"]["local_review_sha256"]
    screen = read_json(screen_path)
    exact = read_json(exact_path)
    assert len(exact["research_questions"]) == len(contract["scope"]["questions"]) == 2
    assert len(exact["exact_spans"]) == len(screen["spans"]) == 24
    assert exact["attributions"] == contract["provenance"]["attributions"]
    for row in exact["exact_spans"]:
        saved = screen["spans"][row["evidence_id"]]
        assert row["source"] == saved["source"] and row["text_sha256"] == saved["text_sha256"]
        assert text_sha256(row["exact_text_local_review_only"]) == row["text_sha256"]
    assert tuple(contract["scope"]["systems"]) == SYSTEMS
    assert screen["contexts"] == contract["scope"]["context_allowlist_candidate"]
    frozen_path = Path(contract["configuration"]["artifact"])
    assert len(check_seal(frozen_path.parent)) == 6
    assert file_sha256(frozen_path) == contract["configuration"]["sha256"]
    config = read_json(frozen_path)
    assert config["endpoint"] == "https://api.groq.com/openai/v1/chat/completions"
    assert (config["model"], config["service_tier"], config["sdk_automatic_retries"]) == ("openai/gpt-oss-120b", "on_demand", 0)
    assert config["assessment"]["prompt_version"] == ASSESS_PROMPT and config["generation"]["prompt_version"] == GENERATE_PROMPT
    prior = read_json(APPROVAL_PARENT / "assessment-results.json")
    initial_observation = read_json(APPROVAL_PARENT / "provider-observations.json")["observations"][-1]
    assert prior["cumulative_attempts"] == 4 and prior["cumulative_usage"]["total_tokens"] == 1994
    return contract, screen, exact, config, prior, initial_observation


def approved_questions(inputs, exact, contract):
    records = {}
    for reviewed, bound in zip(exact["research_questions"], contract["scope"]["questions"], strict=True):
        identifier = bound["question_id"]
        guarded_partition(identifier, "train", inputs.phases)
        entry = inputs.entries[identifier]
        assert reviewed["question_id"] == identifier
        assert entry["question_version"] == reviewed["question_version"] == bound["question_version"]
        question = entry["record"]["question"]
        assert question == reviewed["question"] and text_sha256(question) == bound["query_sha256"]
        records[identifier] = Question(identifier, entry["question_version"], "train", question)
    return records


def cleared_request(prompt, stage, question, system, screen, contract):
    tag = "\nEvidence JSON array: "
    header, sep, evidence = prompt.partition(tag)
    instructions = ASSESS_TEXT if stage == "assessment" else GENERATE_TEXT
    expected = instructions + "\nQuery JSON: " + json_data(question.query)
    if stage == "generation":
        expected += "\nAnswer policy JSON: " + json_data({"allow_partial": False})
    if not sep or header != expected:
        raise DefinitelyNotSent("Exact instructions or authorized question did not match.")
    evidence_hash = text_sha256(evidence)
    allowed = [ctx for ctx in screen["contexts"] if ctx["question_id"] == question.identifier
               and ctx["system"] == system and ctx["payload_sha256"] == evidence_hash]
    if not allowed:
        raise DefinitelyNotSent("Context hash outside the reviewed manifest.")
    passages = json.loads(evidence)
    members = [item["evidence_id"] for item in passages]
    if not members or not any(members == row["evidence_ids"] for row in allowed):
        raise DefinitelyNotSent("Ordered passage membership did not match.")
    doc_ids = set()
    for item in passages:
        reviewed = screen["spans"][item["evidence_id"]]
        if item["source"] != reviewed["source"] or text_sha256(item["text"]) != reviewed["text_sha256"]:
            raise DefinitelyNotSent("Exact evidence text or provenance did not match.")
        doc_ids.add(item["source"]["document_id"])
    attributions = contract["provenance"]["attributions"]
    fields = ("title", "creators", "year", "citation_venue", "publication_url", "license_id", "license_url",
              "modification_note")
    attributed = [{"document_id": doc, **{key: attributions[doc][key] for key in fields}} for doc in sorted(doc_ids)]
    outbound = prompt + "\nSource attribution JSON: " + json_data(attributed)
    return outbound, evidence_hash, members


def duration(value):
    pattern = re.fullmatch(r"(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?", value or "")
    if pattern is None or not any(pattern.groups()):
        return None
    return float(pattern[1] or 0) * 60 + float(pattern[2] or 0)


class Pacer:
    def __init__(self, initial):
        self.headers = initial["rate_limit_and_request_headers"]
        self.header_monotonic = monotonic() - max(0, time() - initial["response_created_epoch"])
        self.last_start = None

    def wait(self, outbound, output_limit):
        # This is a conservative planning estimate, not a provider tokenizer.
        tokens = ceil(len(outbound.encode("utf-8")) / 2.35) + 150 + output_limit
        started = monotonic()
        token_limit = self.headers.get("x-ratelimit-limit-tokens")
        remaining = self.headers.get("x-ratelimit-remaining-tokens")
        requests = self.headers.get("x-ratelimit-remaining-requests")
        reset = duration(self.headers.get("x-ratelimit-reset-tokens"))
        if (not token_limit or not token_limit.isdecimal() or not remaining or not remaining.isdecimal()
                or not requests or not requests.isdecimal() or reset is None):
            raise DefinitelyNotSent("Required provider rate-limit headers are unavailable.")
        if tokens > min(TPM, int(token_limit)) or int(requests) < 1 or self.headers.get("retry-after"):
            raise DefinitelyNotSent("Insufficient observable free-tier headroom.")
        token_ready = self.header_monotonic + reset + 1 if int(remaining) < tokens else started
        rpm_ready = self.last_start + 60 / RPM + 0.25 if self.last_start is not None else started
        wait = max(0, token_ready - started, rpm_ready - started)
        if wait:
            sleep(wait)
        self.last_start = monotonic()
        return {"request_token_envelope_estimate": tokens, "pacing_wait_seconds": self.last_start - started,
                "preceding_headers_age_seconds": started - self.header_monotonic,
                "preceding_reported_remaining_tokens": int(remaining),
                "preceding_reported_remaining_requests": int(requests)}

    def observe(self, event):
        self.headers = event["rate_limit_and_request_headers"]
        self.header_monotonic = monotonic()


def instrument(raw, rankings):
    def wrap(name, operation):
        def call(*args, k):
            result = operation(*args, k=k)
            ids = [((row[0] if name == "dense_scores" else row["document"])
                    if name != "dense" else row).metadata["chunk_id"] for row in result]
            rankings.append({"method": name, "k": k, "ranked_chunk_ids": ids})
            return result
        return call
    return type(raw)(wrap("dense_scores", raw.dense_scores), wrap("dense", raw.dense),
                     wrap("bm25", raw.bm25), wrap("fusion", raw.fuse))


def run_pilot(run, contract, screen, exact, frozen, prior, first, questions, engine, model, ridge, original, index_hashes):
    helper = runpy.run_path(str(TRANSPORT_PARENT / "verify_synthetic_v2.py"))
    runtime = frozen["runtime"]
    def settings(stage):
        return ModelSettings(frozen["model"], POLICY_VERSION, frozen["temperature"],
                             frozen[stage]["max_completion_tokens"], frozen["seed"])
    config = RunConfig(settings("generation"), settings("assessment"), packer=runtime["packer"],
                       context=ContextLimits(**runtime["context"]), max_rounds=runtime["max_rounds"],
                       max_assessments=runtime["max_assessments"], max_backend_calls=runtime["max_backend_calls"],
                       safe_saturation_stop=runtime["safe_saturation_stop"])
    pacer = Pacer(first)

    class PilotTransport(helper["GroqSynthetic"]):
        adapter_id = "groq-research-pilot-attribution-v1"
        question = None
        system = None
        scope = None

        def save(self, event):
            event.update(self.scope)
            if "synthetic_response_text" in event:
                event["response_text"] = event.pop("synthetic_response_text")
            super().save(event)
            if event.get("http_status") == 200:
                pacer.observe(event)
                if event.get("system_fingerprint"):
                    self.previous_fingerprint = event["system_fingerprint"]

        def send(self, prompt, model_settings, request_fingerprint):
            stage = "assessment" if model_settings == config.assessment else "generation"
            if model_settings != settings(stage) or self.question is None:
                raise DefinitelyNotSent("Unfrozen model settings or missing job clearance.")
            outbound, payload_hash, members = cleared_request(prompt, stage, self.question, self.system, screen, contract)
            pacing = pacer.wait(outbound, model_settings.max_output_tokens)
            self.scope = {"question_id": self.question.identifier, "question_version": self.question.version,
                          "system": self.system, "payload_sha256": payload_hash, "supplied_evidence_ids": members,
                          "request_body_prompt_sha256": text_sha256(outbound), **pacing}
            self.stage = (stage, frozen[stage])
            return super().send(outbound, model_settings, request_fingerprint)

    key = dotenv_values(".env", interpolate=False).get("GROQ_API_KEY", "")
    mask = sha256((key[:4] + "..." + key[-4:]).encode("ascii")).hexdigest()
    if mask != "723882785bd3e9623cd4a196ab037af2b0e9b84d97ab0771b630468ff75fd7dc":
        raise SystemExit("Verified project key does not match.")
    checkpoint_path = run / "checkpoint.sqlite3"
    if checkpoint_path.exists():
        raise SystemExit("Existing attempt ledger requires inspection. This runner will not start again.")
    # All pilot calls are first attempts. No retry path is enabled, so allocated contingency stays unused.
    budget = Budget(total=30, assessment=14, generation=16)
    assert prior["cumulative_attempts"] + budget.total + 4 <= 40
    sequence = [(question, system) for question in questions.values() for system in SYSTEMS]
    identity = fingerprint([file_sha256(APPROVAL_PARENT / "SHA256SUMS.txt"), contract, asdict(config),
                            index_hashes, PilotTransport.adapter_id, [asdict(q) for q in questions.values()]])
    atomic_json(run / "authorized-execution.json", {
        "approval": "User verified the two question and 24 exact passage hashes and authorized transmission to Groq.",
        "parent_run": APPROVAL_PARENT.as_posix(), "identity": identity, "guard": POLICY_VERSION,
        "pilot_first_attempt_caps": asdict(budget), "contingency_cap": 4, "retry_execution_enabled": False,
        "daily_token_headroom": None, "last_observed_headers_before_start": pacer.headers,
        "quota_policy": "After each response, pace from live headers. No daily-token assumption. Estimate uses outbound UTF-8 length / 2.35 plus 150 framing tokens and the stage output cap. Provider rate-limit errors pause execution.",
        "attribution_format": "Source attribution JSON appended after the exact approved evidence JSON; unique source documents ordered by document ID.",
        "planned": [{"question_id": q.identifier, "system": system} for q, system in sequence],
    })
    rows = []
    rankings = []
    failed = False
    transport = httpx.HTTPTransport(retries=0, trust_env=False)
    with httpx.Client(transport=transport, timeout=35, trust_env=False, follow_redirects=False,
                      headers={"Authorization": "Bearer " + key}) as client:
        adapter = PilotTransport(client, frozen, run, first["system_fingerprint"])
        wrapped = instrument(make_backends(engine, model), rankings)
        backends = RetrievalBackends(wrapped.dense, wrapped.bm25, wrapped.fuse, HYBRID_DENSE_K, HYBRID_BM25_K)
        with open_checkpoint(checkpoint_path, identity, budget, adapter.adapter_id) as journal:
            runner = PreparedRunner(questions, config, journal, adapter, ridge, backends,
                                    ObservableOriginal(wrapped, original), engine.documents, index_hashes)
            for ordinal, (question, system) in enumerate(sequence):
                tag = {"question_id": question.identifier, "question_version": question.version, "system": system}
                if failed:
                    row = {**tag, "job_status": "not_started_after_stop"}
                else:
                    rankings.clear()
                    start = perf_counter_ns()
                    reserved_before = journal.accounting()["reserved_attempts"]
                    event_before = len(adapter.events)
                    adapter.question, adapter.system = question, system
                    try:
                        row = runner.run(question, system)
                        row["job_status"] = "complete_with_runtime_errors" if row["errors"] else "complete"
                    except CheckpointBlocked as error:
                        failed = True
                        row = {**tag, "job_status": "stopped_by_checkpoint", "stop": str(error)}
                    row["job_elapsed_ns"] = perf_counter_ns() - start
                    row["retrieved_rankings"] = list(rankings)
                    row["actual_attempts_reserved"] = journal.accounting()["reserved_attempts"] - reserved_before
                    row["provider_event_ordinals"] = list(range(event_before, len(adapter.events)))
                    print(f"job {ordinal + 1}/16 {system} {row['job_status']} ({row['actual_attempts_reserved']} attempts)", flush=True)
                rows.append(row)
                atomic_json(run / "per-job-observations.json", {"rows": rows})
            counters = journal.accounting()
    by_stage = Counter(e["stage"] for e in adapter.events)
    run_usage = {field: sum((e.get("usage") or {}).get(field, 0) for e in adapter.events)
                 for field in ("prompt_tokens", "completion_tokens", "total_tokens")}
    reasoning = [e["reasoning_tokens"] for e in adapter.events if type(e.get("reasoning_tokens")) is int]
    run_usage["reasoning_tokens_included_in_completion"] = sum(reasoning) if reasoning else None
    cumulative_usage = {field: ((prior["cumulative_usage"].get(field) or 0) + (value or 0))
                        for field, value in run_usage.items()}
    atomic_json(run / "budget-ledger.json", {
        "pilot_accounting": counters, "attempt_caps": asdict(budget), "contingency_attempts_used": 0,
        "http_responses_by_stage": dict(by_stage), "http_responses": sum(e.get("http_status") is not None for e in adapter.events),
        "pilot_reported_usage": run_usage, "cumulative_attempts": 4 + counters["reserved_attempts"],
        "cumulative_reported_usage": cumulative_usage, "daily_token_headroom": None, "financial_cap_inr": 0,
        "last_reported_headers": adapter.events[-1].get("rate_limit_and_request_headers") if adapter.events else None,
        "usage_receipt_count": sum(isinstance(e.get("usage"), dict) for e in adapter.events),
    })


def main(run):
    offline_environment()
    import torch
    torch.set_num_threads(2)
    contract, screen, exact, config, prior, first = load_approval()
    project = Path.cwd()
    questions = approved_questions(ingest(project), exact, contract)
    inputs = ingest(project)
    original_parent, ridge_parent = parents(project)
    original_meta = read_json(original_parent / "model-descriptors.json")
    original_info = original_meta["original_retrieval_aware"]
    ridge_name = original_meta["query_only_rr_ridge"]["source_id"]
    ridge_info = read_json(ridge_parent / "model-descriptors.json")[ridge_name]
    ridge = load_models(ridge_parent, {ridge_name: ridge_info},
                        population_manifest(inputs, "train")["fingerprint"])[ridge_name]
    original_path = original_parent / original_info["path"]
    assert file_sha256(original_path) == original_info["sha256"]
    original = joblib.load(original_path)
    base = Path("data/benchmarks/academic-multidomain-v1/indexes/retrieval-minilm-v1")
    index = base / "corpus-50"
    manifest_path = index / "index-manifest.json"
    manifest = read_json(manifest_path)
    hashes = {"corpus": manifest["corpus_fingerprint"], "index": file_sha256(manifest_path),
              "ridge": ridge_info["sha256"], "original": original_info["sha256"]}
    assert hashes == screen["input_hashes"]
    model, model_config, _, _ = local_embedder()
    archived = read_json(base / "embedding-manifest.json")["configuration"]
    assert all(model_config[k] == archived[k] for k in model_config if k not in {"torch_threads", "torch_interop_threads"})
    with open_index(index, model, manifest) as (engine, _):
        run_pilot(run, contract, screen, exact, config, prior, first, questions, engine, model, ridge, original, hashes)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
