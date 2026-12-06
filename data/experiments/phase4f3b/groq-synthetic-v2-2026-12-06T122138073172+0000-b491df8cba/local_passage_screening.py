"""Local-only provenance and license screening of the proposed matched pilot."""

import json
from collections import Counter
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace

import joblib

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.embeddings_local import local_embedder, offline_environment
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, text_sha256
from app.benchmark_data.processing import load_extraction
from app.benchmark_data.schema import read_json
from app.evaluation.e2e_prepared import PreparedRunner, Question, RunConfig, SYSTEMS
from app.evaluation.future_e2e_batch import ObservableOriginal
from app.evaluation.local_retrieval import open_index
from app.evaluation.phase4f1 import make_backends
from app.evaluation.phase4f1b import parents
from app.evaluation.provider_checkpoint import Budget, ModelSettings, ProviderCheckpoint
from app.evaluation.router_live import load_models
from app.evaluation.router_training_data import ingest, population_manifest
from app.rag.adaptive_pipeline import abstain
from app.rag.query_routed import RetrievalBackends
from app.rag.sufficiency import Assessment, AssessmentState
from app.research_config import HYBRID_BM25_K, HYBRID_DENSE_K


class LocalPreflight(PreparedRunner):
    def _assessment(self, key, round_, query, context, trace):
        return Assessment(AssessmentState.INSUFFICIENT, "Enumerate possible escalation prefixes locally.",
                          "synthetic-local", "no-network-v1")

    def _generate(self, key, query, context, trace):
        return abstain("local_branch_enumeration"), None


def select(inputs, corpus):
    candidates = {}
    for answerability in ("single_passage", "unanswerable"):
        eligible = sorted(qid for qid, phase in inputs.phases.items() if phase == "train"
                          and inputs.entries[qid]["record"]["answerability"] == answerability
                          and set(inputs.entries[qid]["record"]["source_document_ids"])
                          and all(corpus[doc]["license_or_access"].startswith("CC BY")
                                  for doc in inputs.entries[qid]["record"]["source_document_ids"]))
        qid = eligible[0]
        entry = inputs.entries[qid]
        candidates[qid] = Question(qid, entry["question_version"], "train", entry["record"]["question"])
    return candidates


def review_passage(passage, corpus, pages, chunks):
    source = passage["source"]
    doc = corpus[source["document_id"]]
    chunk = chunks[source["chunk_id"]]
    page = pages[source["document_id"], source["page"]]
    text = page.text[source["start"]:source["end"]]
    if (text != passage["text"] or chunk.text_sha256 != text_sha256(text)
            or chunk.document_id != source["document_id"] or chunk.page_number != source["page"]
            or (chunk.start, chunk.end) != (source["start"], source["end"])):
        raise ValueError("Packed passage does not match its frozen extraction coordinates")
    license_note = doc["license_or_access"]
    return {"source": source, "text_sha256": chunk.text_sha256, "pdf_sha256": doc["sha256"],
            "page_text_sha256": page.text_sha256, "license_record": license_note,
            "attribution": {k: doc[k] for k in ("title", "authors", "source_url", "publication_year")},
            "clearance": "cc_by_recorded_exact_span_needs_third_party_review" if license_note.startswith("CC BY")
            else "redistribution_rights_unverified"}


def main(run):
    offline_environment()
    import torch
    torch.set_num_threads(2)
    project = Path.cwd()
    release = Path("data/benchmarks/academic-multidomain-v1")
    base = release / "indexes/retrieval-minilm-v1"
    index = base / "corpus-50"
    archived_manifest = index / "index-manifest.json"
    inputs = ingest(project)
    corpus = {doc["document_id"]: doc for doc in read_json(release / "corpus.json")["documents"]}
    questions = select(inputs, corpus)
    atomic_json(run / "pilot-questions-local-lock.json", {
        "rule": "Lexicographically first authorized training ID per answerability with only CC BY recorded nominated source documents. Selected before local retrieval or generated outcomes.",
        "questions": [{"id": q.identifier, "version": q.version, "query_sha256": text_sha256(q.query),
                       "answerability_draft": inputs.entries[q.identifier]["record"]["answerability"]}
                      for q in questions.values()],
    })
    host = Path("data/experiments/phase4f3b/groq-verification-2026-12-06T115816305232+0000-f88c6f736e")
    check_seal(host)
    frozen = read_json(host / "proposed-groq-config.json")
    runtime = frozen["runtime"]
    assessment = ModelSettings("local-clearance-only", "no-network-v1", 0, 384, None)
    generation = ModelSettings("local-clearance-only", "no-network-v1", 0, 768, None)
    config = RunConfig(generation, assessment, packer=runtime["packer"],
                       max_rounds=runtime["max_rounds"], max_assessments=runtime["max_assessments"],
                       max_backend_calls=runtime["max_backend_calls"],
                       safe_saturation_stop=runtime["safe_saturation_stop"])

    original_parent, ridge_parent = parents(project)
    check_seal(original_parent)
    check_seal(ridge_parent)
    metadata = read_json(original_parent / "model-descriptors.json")
    ridge_name = metadata["query_only_rr_ridge"]["source_id"]
    ridge_meta = read_json(ridge_parent / "model-descriptors.json")[ridge_name]
    ridge = load_models(ridge_parent, {ridge_name: ridge_meta},
                        population_manifest(inputs, "train")["fingerprint"])[ridge_name]
    original_info = metadata["original_retrieval_aware"]
    original_path = original_parent / original_info["path"]
    assert file_sha256(original_path) == original_info["sha256"]
    original = joblib.load(original_path)
    _, raw_pages, raw_chunks = load_extraction(release)
    pages = {(page.document_id, page.page_number): page for page in raw_pages}
    chunks = {chunk.chunk_id: chunk for chunk in raw_chunks}
    model, configuration, _, _ = local_embedder()
    archived = read_json(base / "embedding-manifest.json")["configuration"]
    assert all(value == archived[name] for name, value in configuration.items()
               if name not in {"torch_threads", "torch_interop_threads"})
    hashes = {"corpus": read_json(archived_manifest)["corpus_fingerprint"], "index": file_sha256(archived_manifest),
              "ridge": ridge_meta["sha256"], "original": original_info["sha256"]}
    spans = {}
    contexts = []
    with open_index(index, model, read_json(archived_manifest)) as (engine, _), closing(sqlite3.connect(":memory:")) as db:
        wrapped = make_backends(engine, model)
        backends = RetrievalBackends(wrapped.dense, wrapped.bm25, wrapped.fuse, HYBRID_DENSE_K, HYBRID_BM25_K)
        journal = ProviderCheckpoint(db, "local-clearance-only", Budget(0, 0, 0), "disabled")
        runner = LocalPreflight(questions, config, journal, SimpleNamespace(adapter_id="disabled"), ridge, backends,
                                ObservableOriginal(wrapped, original), engine.documents, hashes)
        for question in questions.values():
            for system in SYSTEMS:
                row = runner.run(question, system)
                if row["errors"] or not row["supplied_contexts"]:
                    raise ValueError("A matched job did not produce complete local provenance")
                for ordinal, context in enumerate(row["supplied_contexts"]):
                    members = []
                    for passage in context["source_passages"]:
                        record = review_passage(passage, corpus, pages, chunks)
                        eid = passage["evidence_id"]
                        if eid in spans and spans[eid] != record:
                            raise ValueError("Conflicting source bindings for an evidence identifier")
                        spans[eid] = record
                        members.append(eid)
                    contexts.append({"question_id": question.identifier, "system": system, "round": ordinal,
                                     "payload_sha256": context["payload_sha256"], "evidence_ids": members})
        assert journal.accounting()["reserved_attempts"] == 0
    counts = Counter(record["clearance"] for record in spans.values())
    atomic_json(run / "pilot-exact-span-screening.json", {
        "status": "matched_external_sharing_not_cleared", "local_jobs": 2 * len(SYSTEMS),
        "context_occurrences": len(contexts), "exact_spans": len(spans), "span_clearance_counts": dict(counts),
        "approved_span_ids": [], "approved_question_versions": [], "context_variants": contexts,
        "spans": spans, "inputs": hashes, "provider_requests": 0,
        "method": "Local deterministic escalation path assumes insufficient at each eligible assessment, covering every prefix that earlier sufficient/error/abstention decisions could stop at, using the existing two-round ladder and packer.",
        "clearance_requirement": "Every packed span needs permission and compliant attribution for provider transmission, including review of third-party text. Draft query sharing also needs clearance. Fixing the full matched comparison would require permission or an explicitly approved change in retrieval scope.",
    })
    print("Local matched jobs:", 2 * len(SYSTEMS), "context occurrences:", len(contexts), "unique spans:", len(spans), dict(counts))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
