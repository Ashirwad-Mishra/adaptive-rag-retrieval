"""Local-only provenance and license screening of the proposed matched pilot."""

import json
from collections import Counter
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from math import ceil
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
from app.evaluation.diagnostic_protocol import STRATA, diagnostic_stratum
from app.evaluation.e2e_prepared import ASSESS_TEXT, GENERATE_TEXT, PreparedRunner, Question, RunConfig, SYSTEMS
from app.evaluation.future_e2e_batch import ObservableOriginal
from app.evaluation.local_retrieval import open_index
from app.evaluation.phase4f1 import make_backends
from app.evaluation.phase4f1b import parents
from app.evaluation.provider_checkpoint import Budget, ModelSettings, ProviderCheckpoint
from app.evaluation.router_live import load_models
from app.evaluation.router_training_data import PRIMARY, ingest, population_manifest
from app.rag.evidence_context import json_data
from app.rag.adaptive_pipeline import abstain
from app.rag.query_routed import RetrievalBackends
from app.rag.sufficiency import Assessment, AssessmentState
from app.research_config import HYBRID_BM25_K, HYBRID_DENSE_K


class LocalPreflight(PreparedRunner):
    @staticmethod
    def _context_info(context):
        return {**PreparedRunner._context_info(context), "payload": context.payload}

    def _assessment(self, key, round_, query, context, trace):
        return Assessment(AssessmentState.INSUFFICIENT, "Enumerate possible escalation prefixes locally.",
                          "synthetic-local", "no-network-v1")

    def _generate(self, key, query, context, trace):
        return abstain("local_branch_enumeration"), None


def candidates(inputs, corpus, excluded):
    groups = {stratum: [] for stratum in STRATA}
    for qid, partition in inputs.phases.items():
        if qid in excluded or partition not in {"train", "validation"}:
            continue
        entry = inputs.entries[qid]
        record = entry["record"]
        nominated = tuple(sorted(set(record["source_document_ids"])))
        rows = {s: inputs.metrics.get((qid, PRIMARY, s), {}) for s in ("dense", "bm25", "hybrid")}
        cover = {s: row.get("metrics", {}).get("5", {}).get("span_complete_group")
                 for s, row in rows.items() if row.get("evaluation_status") == "scored"}
        usable = tuple(cover.values()) if None not in cover.values() else ()
        stratum = diagnostic_stratum(record["answerability"], len(nominated), usable)
        if stratum is None:
            continue
        source_domains = sorted({corpus[doc]["primary_domain"] for doc in nominated
                                 if doc in corpus and corpus[doc].get("primary_domain")})
        domain = rows["bm25"].get("domain") or (source_domains[0] if source_domains else "unknown")
        info = {"question_id": qid, "question_version": entry["question_version"], "partition": partition,
                "stratum": stratum, "draft_answerability": record["answerability"], "domain": domain,
                "nominated_documents": nominated, "archived_initial_span_coverage_at_5": cover,
                "query_sha256": text_sha256(record["question"])}
        groups[stratum].append((Question(qid, entry["question_version"], partition, record["question"]), info))
    return groups


def assignment_key(pair, domains, documents):
    info = pair[1]
    return (domains[info["domain"]], len(documents.intersection(info["nominated_documents"])),
            info["question_id"])


def attribution(document):
    return {"title": document["title"], "creators": document["authors"], "year": document["publication_year"],
            "citation_venue": "Proceedings of Machine Learning Research" if
            "PMLR" in document["license_or_access"] else "ACL Anthology",
            "publication_url": document["source_url"], "license_id": "CC-BY-4.0",
            "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "modification_note": "Text excerpted from the published PDF with extraction and line wrapping."}


def request_reservations(query, context, corpus):
    evidence = context["payload"]
    items = json.loads(evidence)
    source_ids = sorted({item["source"]["document_id"] for item in items})
    attributed = [{"document_id": doc, **attribution(corpus[doc])} for doc in source_ids]
    common = "\nEvidence JSON array: " + evidence + "\nSource attribution JSON: " + json_data(attributed)
    assessment = ASSESS_TEXT + "\nQuery JSON: " + json_data(query) + common
    generation = (GENERATE_TEXT + "\nQuery JSON: " + json_data(query) +
                  "\nAnswer policy JSON: " + json_data({"allow_partial": False}) + common)
    return {stage: {"outbound_utf8_bytes": len(prompt.encode("utf-8")),
                    "token_envelope_estimate": ceil(len(prompt.encode("utf-8")) / 2.35) + 150 + limit,
                    "output_cap": limit, "outbound_text_sha256": text_sha256(prompt)}
            for stage, prompt, limit in (("assessment", assessment, 384), ("generation", generation, 768))}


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
    policy = read_json(run / "selection-policy.json")
    assert tuple(policy["strata_and_precedence"]) == STRATA
    parent = Path("data/experiments/phase4f3b/groq-assessment-clearance-2026-12-06T123352582266+0000-b743aac518")
    pilot = Path("data/experiments/phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278")
    assert len(check_seal(pilot)) == 13 and len(check_seal(parent)) == 11
    pilot_contract = read_json(parent / "micro-pilot-execution-manifest.json")
    exclusions = {q["question_id"] for q in pilot_contract["scope"]["questions"]}
    pools = candidates(inputs, corpus, exclusions)
    screening = []
    selected = []
    spans = {}
    domains = Counter()
    nominated = set()
    emitted_contexts = []

    @lru_cache(maxsize=128)
    def vector(query):
        return model.embed_query(query)

    proxy = SimpleNamespace(embed_query=vector)
    with open_index(index, model, read_json(archived_manifest)) as (engine, _), closing(sqlite3.connect(":memory:")) as db:
        raw = make_backends(engine, proxy)
        journal = ProviderCheckpoint(db, "diagnostic-license-only", Budget(0, 0, 0), "disabled")
        wrapped = type(raw)(lru_cache(maxsize=256)(raw.dense_scores), lru_cache(maxsize=256)(raw.dense),
                            lru_cache(maxsize=256)(raw.bm25), raw.fuse)
        backends = RetrievalBackends(wrapped.dense, wrapped.bm25, wrapped.fuse, HYBRID_DENSE_K, HYBRID_BM25_K)
        comparator = ObservableOriginal(wrapped, original)
        for stratum, pool in pools.items():
            untried = list(pool)
            accepted = 0
            while untried and accepted < policy["target_per_stratum"]:
                question, binding = min(untried, key=lambda pair: assignment_key(pair, domains, nominated))
                untried.remove((question, binding))
                runner = LocalPreflight({question.identifier: question}, config, journal,
                                        SimpleNamespace(adapter_id="disabled"), ridge, backends, comparator,
                                        engine.documents, hashes)
                question_spans = {}
                variants = []
                blocker = None
                for system in SYSTEMS:
                    row = runner.run(question, system)
                    if row["errors"] or not row["supplied_contexts"]:
                        raise ValueError("A diagnostic candidate could not be screened")
                    for ordinal, context in enumerate(row["supplied_contexts"]):
                        assert text_sha256(context["payload"]) == context["payload_sha256"]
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
                                         "payload_sha256": context["payload_sha256"], "evidence_ids": members,
                                         "request_reservations": request_reservations(question.query, context, corpus)})
                    if blocker is not None:
                        break
                screening.append({**binding, "screen_passed": blocker is None, "first_blocked_span": blocker})
                if blocker is None:
                    selected.append(binding)
                    accepted += 1
                    domains[binding["domain"]] += 1
                    nominated.update(binding["nominated_documents"])
                    for eid, record in question_spans.items():
                        if eid in spans and spans[eid] != record:
                            raise ValueError("Conflicting selected passage bindings")
                        spans[eid] = record
                    emitted_contexts.extend(variants)
            print(stratum, "eligible pool", len(pool), "screened", len(pool)-len(untried), "selected", accepted, flush=True)
        assert journal.accounting()["reserved_attempts"] == 0
    atomic_json(run / "diagnostic-screening.json", {
        "population_counts": {key: len(pool) for key, pool in pools.items()},
        "screened": screening, "selected": selected, "spans": spans, "contexts": emitted_contexts,
        "input_hashes": hashes, "provider_requests": 0, "excluded_micro_pilot_questions": sorted(exclusions),
        "external_sharing": "owner confirmation required for exact draft question text and residual third-party rights",
    })


if __name__ == "__main__":
    main(Path(sys.argv[1]))
