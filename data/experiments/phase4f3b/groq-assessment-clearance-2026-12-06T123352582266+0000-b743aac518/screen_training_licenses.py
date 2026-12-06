"""Local-only provenance and license screening of the proposed matched pilot."""

import json
from collections import Counter
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import sqlite3
import re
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


def eligible_questions(inputs, answerability):
    for qid in sorted(inputs.phases):
        if inputs.phases[qid] != "train":
            continue
        entry = inputs.entries[qid]
        if entry["record"]["answerability"] == answerability:
            yield Question(qid, entry["question_version"], "train", entry["record"]["question"])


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
    clearance = "cc_by_recorded_exact_span_needs_third_party_review"
    if not license_note.startswith("CC BY"):
        clearance = "redistribution_rights_unverified"
    elif re.search(r"(?i)Document [AB] \(Wrong|Document [AB] \(Correct|reproduced with permission|reprinted with permission", text):
        clearance = "external_example_or_reuse_notice_requires_separate_rights"
    return {"source": source, "text_sha256": chunk.text_sha256, "pdf_sha256": doc["sha256"],
            "page_text_sha256": page.text_sha256, "license_record": license_note,
            "attribution": {k: doc[k] for k in ("title", "authors", "source_url", "publication_year")},
            "clearance": clearance}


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
    screening = []
    selected = []
    spans = {}
    emitted_contexts = []

    @lru_cache(maxsize=128)
    def vector(query):
        return model.embed_query(query)

    proxy = SimpleNamespace(embed_query=vector)
    with open_index(index, model, read_json(archived_manifest)) as (engine, _), closing(sqlite3.connect(":memory:")) as db:
        shared = make_backends(engine, proxy)
        journal = ProviderCheckpoint(db, "local-clearance-only", Budget(0, 0, 0), "disabled")
        # Fields on this dataclass are callable retrieval operations. Fusion accepts lists and stays uncached.
        wrapped = type(shared)(lru_cache(maxsize=128)(shared.dense_scores), lru_cache(maxsize=128)(shared.dense),
                               lru_cache(maxsize=128)(shared.bm25), shared.fuse)
        backends = RetrievalBackends(wrapped.dense, wrapped.bm25, wrapped.fuse, HYBRID_DENSE_K, HYBRID_BM25_K)
        comparator = ObservableOriginal(wrapped, original)
        for answerability in ("single_passage", "unanswerable"):
            for question in eligible_questions(inputs, answerability):
                runner = LocalPreflight({question.identifier: question}, config, journal,
                                        SimpleNamespace(adapter_id="disabled"), ridge, backends, comparator,
                                        engine.documents, hashes)
                binding = {"question_id": question.identifier, "question_version": question.version,
                           "query_sha256": text_sha256(question.query), "draft_answerability": answerability}
                question_spans = {}
                variants = []
                blocker = None
                for system in SYSTEMS:
                    row = runner.run(question, system)
                    if row["errors"] or not row["supplied_contexts"]:
                        raise ValueError("A matched job did not produce complete local provenance")
                    for ordinal, context in enumerate(row["supplied_contexts"]):
                        members = []
                        for passage in context["source_passages"]:
                            record = review_passage(passage, corpus, pages, chunks)
                            eid = passage["evidence_id"]
                            if record["clearance"] != "cc_by_recorded_exact_span_needs_third_party_review":
                                blocker = {"system": system, "round": ordinal, "evidence_id": eid,
                                           "source": record["source"], "text_sha256": record["text_sha256"],
                                           "reason": record["clearance"]}
                                break
                            if eid in question_spans and question_spans[eid] != record:
                                raise ValueError("Conflicting source bindings for a passage")
                            question_spans[eid] = record
                            members.append(eid)
                        if blocker is not None:
                            break
                        variants.append({"question_id": question.identifier, "system": system, "round": ordinal,
                                         "payload_sha256": context["payload_sha256"], "evidence_ids": members})
                    if blocker is not None:
                        break
                screening.append({**binding, "document_license_passed": blocker is None, "first_blocked_span": blocker})
                if blocker is None:
                    selected.append(binding)
                    for eid, record in question_spans.items():
                        if eid in spans and spans[eid] != record:
                            raise ValueError("Conflicting shortlisted passage bindings")
                        spans[eid] = record
                    emitted_contexts.extend(variants)
                    break
        assert journal.accounting()["reserved_attempts"] == 0
    atomic_json(run / "licensing-screening.json", {
        "policy": "Training only. Lexicographically first candidate in each predefined answerability category whose possible supplied contexts all have recorded CC BY document eligibility and pass the explicit external-example and restricted-reuse exclusion screen. No quality metrics or model outcomes used; stop a rejected candidate at its first blocked passage.",
        "question_pool_order": ["single_passage", "unanswerable"],
        "screened": screening,
        "shortlist": selected,
        "spans": spans, "contexts": emitted_contexts, "input_hashes": hashes,
        "provider_requests": 0,
        "external_sharing_clearance": "requires_exact_content_and_question_permissions_review",
    })
    print("Screened:", dict(Counter((r["draft_answerability"] + ":" + str(r["document_license_passed"])) for r in screening)))
    print("Shortlisted:", [row["draft_answerability"] for row in selected], "context occurrences:", len(emitted_contexts),
          "unique spans:", len(spans))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
