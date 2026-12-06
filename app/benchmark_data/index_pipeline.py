"""Build, reopen and verify the Phase 3C expanded-corpus retrieval indexes."""

import argparse
import json
import shutil
import tempfile
from collections import defaultdict
from dataclasses import asdict
from math import isfinite
from pathlib import Path

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.embeddings_local import (
    CACHE_FILE, cache_fingerprint, embed_release, local_embedder, read_cache,
)
from app.benchmark_data.identifiers import file_sha256, fingerprint, make_chunk, text_sha256
from app.benchmark_data.processing import (
    INDEX_VERSION, SIZES, extract_release, filter_chunks, load_extraction,
    manifest_inputs, normalized_span, processing_config, recursive_spans,
)
from app.benchmark_data.retrieval_indexes import (
    BM25_FILE, HNSW, HYBRID, build_release, chunk_documents, document_map,
    file_inventory, load_bm25, persistent_chroma, validate_dense, verify_documents,
    verify_chroma_sqlite,
)
from app.research_config import RETRIEVAL_K
from app.retrieval.hybrid_retriever import HybridRetriever

DIAGNOSTICS = (
    ("nlp_llm_rag", "Unstructured Evidence Attribution for Long Context Query Focused Summarization",
     "attributing extracted evidence in long context query-focused summarization"),
    ("machine_learning", "Graph Neural Network Generalization With Gaussian Mixture Model Based Augmentation",
     "Gaussian mixture augmentation and graph neural network generalization"),
    ("cybersecurity_privacy", "Websites' Global Privacy Control Compliance at Scale and over Time",
     "websites honoring Global Privacy Control signals over time"),
    ("distributed_cloud", "GPREEMPT: GPU Preemptive Scheduling Made General and Efficient",
     "GPREEMPT preemptive GPU scheduling for shared workloads"),
    ("networks_iot", "BLADE: Adaptive Wi-Fi Contention Control for Next-Generation Real-Time Communication",
     "BLADE adaptive Wi-Fi contention control for real-time communication"),
)


def verify_extraction(release: Path, report: dict, pages: list, chunks: list) -> dict:
    """Reproduce every span and verify its mapping to original extracted text."""
    source = json.loads((release / "extracted" / "page-provenance.json").read_bytes())
    info = {(item["document_id"], item["page_number"]): item for item in source["records"]}
    if len(info) != len(pages) or len(info) != len(source["records"]):
        raise ValueError("Page mapping membership differs from extracted pages")
    by_page = defaultdict(list)
    for chunk in chunks:
        by_page[chunk.document_id, chunk.page_number].append(chunk)
    config = processing_config()
    if asdict(config) != report["preprocessing"]:
        raise ValueError("Local preprocessing configuration changed after extraction")
    count = 0
    for page in pages:
        key = page.document_id, page.page_number
        mapping = info[key]
        raw = mapping["original_text"]
        left, right = normalized_span(raw, 0, len(raw))
        if ((left, right) != (mapping["original_start"], mapping["original_end"])
                or raw[left:right] != page.text
                or len(raw) != mapping["original_characters"]
                or len(page.text) != mapping["normalized_characters"]
                or text_sha256(page.text) != page.text_sha256
                or page.text_sha256 != mapping["normalized_text_sha256"]):
            raise ValueError(f"Incorrect page-to-original mapping: {key}")
        expected = [make_chunk(page, start, end, config)
                    for start, end in recursive_spans(page.text)]
        if expected != by_page.pop(key, []) or len(expected) != mapping["chunk_count"]:
            raise ValueError(f"Chunk replay differs on page {key}")
        count += len(expected)
    if by_page or count != len(chunks) or len({item.chunk_id for item in chunks}) != count:
        raise ValueError("Found orphaned or duplicate chunks")
    return {"pages_replayed": len(pages), "chunks_replayed": count,
            "original_span_mapping": "passed", "stable_chunk_id_replay": "passed"}


def local_resources(release: Path) -> tuple:
    extraction, pages, chunks = load_extraction(release)
    source, subsets, _ = manifest_inputs(release)
    for size in SIZES:
        if file_sha256(release / "subsets" / f"corpus-{size}.json") != (
            extraction["source_subset_hashes"][str(size)]
        ):
            raise ValueError(f"Source subset changed since extraction: corpus-{size}")
    directory = release / "indexes" / INDEX_VERSION
    embeddings = json.loads((directory / "embedding-manifest.json").read_bytes())
    if (embeddings["source_chunks_sha256"] != extraction["content_hashes"]["chunks.json"]
            or embeddings["cache_sha256"] != file_sha256(directory / CACHE_FILE)
            or embeddings["configuration_fingerprint"] !=
            cache_fingerprint(embeddings["configuration"])):
        raise ValueError("The archived embedding cache fingerprints differ")
    vectors, token_counts = read_cache(
        directory / CACHE_FILE, embeddings["configuration_fingerprint"],
    )
    if (vectors.keys() != {item.text_sha256 for item in chunks} or
            any(tokens < 1 for tokens in token_counts.values())):
        raise ValueError("Embedding membership or token counts differ")
    return directory, extraction, pages, chunks, source, subsets, embeddings, vectors


def verified_subset(directory: Path, size: int, release: Path, chosen: list,
                    subset: dict, embeds: dict) -> tuple[Path, dict]:
    folder = directory / f"corpus-{size}"
    path = folder / "index-manifest.json"
    report = json.loads(path.read_bytes())
    files = file_inventory(folder)
    del files["index-manifest.json"]
    if (report["benchmark_version"] != release.name
            or report["index_version"] != INDEX_VERSION
            or files != report["file_sha256_after_clean_close"]
            or report["chunk_count"] != len(chosen)
            or report["chunk_collection_fingerprint"] !=
            fingerprint([item.chunk_id for item in chosen])
            or report["corpus_fingerprint"] != fingerprint(subset["documents"])
            or report["subset_manifest_sha256"] != file_sha256(
                release / "subsets" / f"corpus-{size}.json"
            )
            or report["document_ids"] != [row["document_id"] for row in subset["documents"]]
            or report["pdf_sha256"] != {row["local_path"]: row["sha256"]
                                        for row in subset["documents"]}
            or report["embedding_cache_sha256"] != embeds["cache_sha256"]
            or report["embedding_configuration_fingerprint"] !=
            embeds["configuration_fingerprint"]
            or report["chroma"]["vector_count"] != len(chosen)
            or any(report["chroma"]["hnsw"].get(key) != value for key, value in HNSW.items())
            or report["hybrid"] != HYBRID
            or report["validation_status"] != "passed"):
        raise ValueError(f"Index manifest differs from corpus-{size}")
    return folder, report


def verify_ranked(ranking: list[tuple], expected: dict, *, ascending: bool,
                  k: int = RETRIEVAL_K) -> list[dict]:
    if len(ranking) != k:
        raise ValueError("Unexpected retrieval result count")
    seen = set()
    hits = []
    scores = []
    for document, value in ranking:
        key = document.metadata["chunk_id"]
        source = expected.get(key)
        if (key in seen or source is None or document.page_content != source.page_content
                or document.metadata != source.metadata):
            raise ValueError(f"Result {key} duplicates an ID or differs from the subset")
        score = float(value)
        if not isfinite(score):
            raise ValueError("Nonfinite retrieval score")
        seen.add(key)
        scores.append(score)
        hits.append({"chunk_id": key, "document_id": document.metadata["document_id"],
                     "page_number": document.metadata["page_number"], "score": score,
                     "text_sha256": text_sha256(document.page_content)})
    if scores != sorted(scores, reverse=not ascending):
        raise ValueError("Retrieval scores are not in the expected order")
    return hits


def smoke_release(release: Path) -> Path:
    from langchain_chroma import Chroma

    directory, _, pages, chunks, source, subsets, embeds, vectors = local_resources(release)
    output = directory / "smoke-report.json"
    if output.exists():
        raise FileExistsError("A smoke report already exists for this index version")
    diagnostics = []
    smallest = {row["document_id"]: row["primary_domain"]
                for row in subsets[10]["documents"]}
    for domain, title, text in DIAGNOSTICS:
        matching = [doc for doc in source.documents
                    if doc.title == title and smallest.get(doc.document_id) == domain]
        if len(matching) != 1:
            raise ValueError(f"Diagnostic anchor absent from smallest subset: {title}")
        diagnostics.append({"domain": domain, "query": text, "anchor_title": title,
                            "anchor_document_id": matching[0].document_id})
    definition = {
        "purpose": "Technical diagnostics only; never training, validation or test questions.",
        "queries": diagnostics,
    }
    definitions = directory / "diagnostic-queries.json"
    if definitions.exists():
        if json.loads(definitions.read_bytes()) != definition:
            raise ValueError("Previously recorded diagnostic definitions differ")
    else:
        atomic_json(definitions, definition)
    embedding, loaded_config, _, _ = local_embedder()
    if cache_fingerprint(loaded_config) != embeds["configuration_fingerprint"]:
        raise ValueError("Query embedding configuration differs from the built indexes")
    checks = []
    manifest_hashes = {}
    for size, subset in subsets.items():
        members = {row["document_id"] for row in subset["documents"]}
        chosen = filter_chunks(chunks, members)
        folder, manifest = verified_subset(directory, size, release, chosen, subset, embeds)
        manifest_hashes[str(size)] = file_sha256(folder / "index-manifest.json")
        expected_documents = chunk_documents(chosen, pages, source)
        expected = document_map(expected_documents)
        bm25 = load_bm25(folder / BM25_FILE)
        verify_documents(bm25.documents, expected_documents)
        with tempfile.TemporaryDirectory(prefix=".smoke-", dir=directory) as scratch:
            copied = Path(scratch) / "chroma"
            shutil.copytree(folder / "chroma", copied)
            if file_inventory(copied) != file_inventory(folder / "chroma"):
                raise ValueError("The disposable index copy differs before reopening")
            with persistent_chroma(copied, directory) as client:
                name = manifest["chroma"]["collection_name"]
                collection = client.get_collection(name, embedding_function=None)
                validate_dense(collection, expected_documents, vectors)
                dense = Chroma(client=client, collection_name=name, embedding_function=embedding,
                               create_collection_if_not_exists=False)
                hybrid = HybridRetriever(bm25.documents, dense, bm25_retriever=bm25)
                for row in diagnostics:
                    query = row["query"]
                    dense_ranked = dense.similarity_search_with_score(query, k=RETRIEVAL_K)
                    lexical = [(hit["document"], hit["score"]) for hit in bm25.retrieve(query)]
                    fused = [(hit["document"], hit["score"]) for hit in hybrid.retrieve(query)]
                    checks.append({
                        "subset": size, "domain": row["domain"], "status": "passed",
                        "dense": verify_ranked(dense_ranked, expected, ascending=True),
                        "bm25": verify_ranked(lexical, expected, ascending=False),
                        "hybrid": verify_ranked(fused, expected, ascending=False),
                    })
        verified_subset(directory, size, release, chosen, subset, embeds)
        print(f"Smoke corpus-{size}: five diagnostics across three retrievers passed",
              flush=True)
    atomic_json(output, {
        "status": "passed", "unique_diagnostics": len(diagnostics),
        "tested_rankings": 3 * len(checks), "indexes_reopened": list(SIZES),
        "reopening": "Each index was reopened from a verified disposable copy",
        "query_set_sha256": file_sha256(definitions), "checks": checks,
        "index_manifest_sha256": manifest_hashes,
    })
    return output


def verify_release(release: Path) -> dict:
    directory, extraction, pages, chunks, source, subsets, embeds, _ = local_resources(release)
    replay = verify_extraction(release, extraction, pages, chunks)
    indexes = {}
    for size, subset in subsets.items():
        members = {row["document_id"] for row in subset["documents"]}
        chosen = filter_chunks(chunks, members)
        folder, record = verified_subset(directory, size, release, chosen, subset, embeds)
        bm25 = load_bm25(folder / BM25_FILE)
        verify_documents(bm25.documents, chunk_documents(chosen, pages, source))
        indexes[size] = {
            "papers": size, "chunks": len(chosen),
            "dense_vectors": record["chroma"]["vector_count"],
            "sqlite_integrity": verify_chroma_sqlite(folder / "chroma"),
            "sqlite_build_validation": record["chroma"].get("sqlite_integrity"),
            "dense_file_bytes": sum(path.stat().st_size for path in (folder / "chroma").rglob("*")
                                    if path.is_file()),
            "bm25": record["bm25"], "bm25_resource_bytes": (folder / BM25_FILE).stat().st_size,
            "index_bytes_including_manifest": sum(path.stat().st_size for path in folder.rglob("*")
                                                  if path.is_file()),
            "build_seconds": record["build_seconds"],
            "dense_seconds": record["chroma"]["seconds"],
            "index_manifest_sha256": file_sha256(folder / "index-manifest.json"),
            "stored_text_and_membership": "passed",
        }
    smoke = json.loads((directory / "smoke-report.json").read_bytes())
    if smoke["status"] != "passed" or smoke["tested_rankings"] != 45:
        raise ValueError("Required bounded smoke checks are incomplete")
    expected_manifests = {str(size): row["index_manifest_sha256"]
                          for size, row in indexes.items()}
    if (smoke["index_manifest_sha256"] != expected_manifests
            or smoke["query_set_sha256"] != file_sha256(directory / "diagnostic-queries.json")):
        raise ValueError("The smoke report does not match the published indexes or queries")
    return {"benchmark_version": release.name, "index_version": INDEX_VERSION,
            "status": "passed", "verification": replay, "extraction": extraction,
            "embedding": embeds, "indexes": indexes,
            "smoke": {key: value for key, value in smoke.items() if key != "checks"}}


def write_report(release: Path) -> Path:
    result = verify_release(release)
    directory = release / "indexes" / INDEX_VERSION
    machine = directory / "indexing-report.json"
    if machine.exists():
        raise FileExistsError("An indexing report already exists")
    result["smoke"]["report_sha256"] = file_sha256(directory / "smoke-report.json")
    result["extraction"]["lowest_chunk_count_documents"] = sorted(
        result["extraction"]["chunks_per_document"],
        key=lambda document: (document["chunks"], document["document_id"]),
    )[:5]
    atomic_json(machine, result)
    e = result["extraction"]
    m = result["embedding"]
    config = m["configuration"]
    lengths = e["chunk_length"]
    rows = [
        "# Phase 3C corpus processing and indexes",
        "",
        f"Processed **{e['pages']:,} pages** and **{e['chunks']:,} actual chunks**. "
        f"The historical splitter produced the same chunk text on all "
        f"**{e['historical_text_parity_pages']:,} pages**. "
        f"Retained **{e['chunks_from_flagged_pages']:,}** chunks from flagged pages. "
        f"The extraction heuristic marked **{e['heuristically_usable_pages']:,}** pages "
        f"usable. There were **{e['empty_pages']}** empty pages and "
        f"**{len(e['excluded_pages'])}** pages without chunks.",
        "",
        f"Chunk lengths range from {lengths['min']} to {lengths['max']} characters, "
        f"with mean {lengths['mean']:.2f} and median {lengths['median']}.",
        "",
        "| Primary domain | Chunks |", "| --- | ---: |",
    ]
    rows.extend(
        f"| {name} | {count:,} |" for name, count in e["chunks_per_domain"].items()
    )
    rows.extend([
        "", "The five lowest chunk counts were:",
        "",
    ])
    rows.extend(
        f"- `{document['filename']}` had {document['chunks']} chunks."
        for document in e["lowest_chunk_count_documents"]
    )
    rows.extend([
        "",
        "Page warnings: " + ", ".join(
            f"{warning} ({count})" for warning, count in e["warning_counts"].items()
        ) + ".",
        "",
        f"Encoded **{m['new_embeddings']:,}** unique text entries in "
        f"**{m['runtime_seconds']:.2f} seconds** including token counting and cache writes. "
        f"The cache was "
        f"**{m['cache_file_bytes']:,} bytes**. "
        f"**{m['chunks_above_token_limit']:,}** chunks exceeded the model input limit.",
        "",
        f"The model was `{config['model']}` at `{config['model_revision']}`, "
        f"with dimension {config['dimension']}, device {config['device']}, "
        f"batch size {config['batch_size']}, and {config['precision']} output. "
        "The checkpoint's Normalize module produced unit-length vectors. "
        f"The input limit was {config['max_sequence_tokens_including_special_tokens']} tokens "
        f"and the longest input was {m['maximum_untruncated_input_tokens']} tokens.",
        "",
        "| Papers | Chunks / vectors | Dense bytes | BM25 bytes | BM25 init s | Full build s |",
        "| ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for size, item in result["indexes"].items():
        rows.append(
            f"| {size} | {item['chunks']:,} | "
            f"{item['dense_file_bytes']:,} | {item['bm25_resource_bytes']:,} | "
            f"{item['bm25']['initialization_seconds']:.2f} | "
            f"{item['build_seconds']:.2f} |"
        )
    rows.extend([
        "", "The dense indexes use L2 with HNSW construction/search ef 100 and "
        "16 maximum neighbors. BM25 uses independently fitted Okapi statistics "
        "for each subset, with k1 1.5, b 0.75, and epsilon 0.25. Hybrid uses 10 "
        "dense and 10 BM25 candidates, RRF constant 60, and returns five results.",
        "",
        "All 45 technical rankings passed on disposable copies of the three indexes.",
        "Dense resource verification compared every stored ID, text, metadata record,",
        "and vector to its authoritative chunk and cache entry.",
        "SQLite integrity checks passed for the three closed databases.",
        "",
        "The build recorded deterministic insertion order. Bitwise HNSW repeatability",
        "was not tested. These diagnostics measure operational consistency only.",
        "The historical router has no validation on the expanded collection.",
        "",
    ])
    atomic_bytes(directory / "indexing-report.md", "\n".join(rows).encode("utf-8"))
    return machine


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("extract", "embed", "build", "smoke", "report"))
    parser.add_argument("release", type=Path)
    args = parser.parse_args()
    repository = Path(__file__).resolve().parents[2]
    release = args.release.resolve()
    if release.parent != repository / "data/benchmarks":
        parser.error("The release must be a direct child of data/benchmarks")
    actions = {"extract": extract_release, "embed": embed_release, "build": build_release,
               "smoke": smoke_release, "report": write_report}
    print(actions[args.stage](release), flush=True)


if __name__ == "__main__":
    main()
