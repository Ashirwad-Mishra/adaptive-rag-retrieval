"""Build isolated dense and lexical resources and verify complete membership."""

import gzip
import json
import os
import sqlite3
import tempfile
import tracemalloc
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from importlib.metadata import version
from math import isfinite
from pathlib import Path
from time import perf_counter

import numpy as np
from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.embeddings_local import CACHE_FILE, read_cache, validate_vectors
from app.benchmark_data.identifiers import file_sha256, fingerprint, text_sha256
from app.benchmark_data.processing import (
    INDEX_VERSION, SIZES, filter_chunks, load_extraction, manifest_inputs,
)
from app.evaluation.run_manifest import git_state
from app.research_config import (
    BM25_B, BM25_EPSILON, BM25_K1, HYBRID_BM25_K, HYBRID_DENSE_K,
    RETRIEVAL_K, RRF_CONSTANT,
)
from app.retrieval.bm25_retriever import BM25Retriever
from app.retrieval.existing_index import collection_metadata

HNSW = {"space": "l2", "ef_construction": 100, "ef_search": 100, "max_neighbors": 16}
BM25_FILE = "bm25.json.gz"
BATCH = 256
BM25_FIELDS = ("corpus_size", "avgdl", "doc_freqs", "idf", "doc_len", "average_idf")

HYBRID = {
    "retrieval_k": RETRIEVAL_K, "dense_candidate_k": HYBRID_DENSE_K,
    "bm25_candidate_k": HYBRID_BM25_K, "rrf_constant": RRF_CONSTANT,
    "rank_base": 1, "tie": "stable descending score, dense then BM25 insertion order",
}


def bm25_parameters() -> dict:
    return {
        "algorithm": "BM25Okapi", "rank_bm25_version": version("rank-bm25"),
        "k1": BM25_K1, "b": BM25_B, "epsilon": BM25_EPSILON,
        "tokenizer": "app.retrieval.bm25_retriever.tokenize",
        "score_tie": "original corpus insertion order",
    }


def file_inventory(root: Path) -> dict[str, str]:
    return {path.relative_to(root).as_posix(): file_sha256(path)
            for path in sorted(root.rglob("*")) if path.is_file()}


def blocks(rows: list, size: int = BATCH) -> Iterator[list]:
    for index in range(0, len(rows), size):
        yield rows[index:index + size]


def chunk_documents(chunks, pages, source_manifest) -> list[Document]:
    page_text = {(page.document_id, page.page_number): page.text for page in pages}
    filenames = {doc.document_id: doc.local_filename for doc in source_manifest.documents}
    results = []
    for chunk in chunks:
        page = page_text[chunk.document_id, chunk.page_number]
        text = page[chunk.start:chunk.end]
        if text_sha256(text) != chunk.text_sha256:
            raise ValueError(f"Chunk source text has changed: {chunk.chunk_id}")
        filename = filenames[chunk.document_id]
        metadata = {
            "source": filename, "document_name": filename,
            "document_id": chunk.document_id, "page_number": chunk.page_number,
            "chunk_id": chunk.chunk_id, "start": chunk.start, "end": chunk.end,
            "text_sha256": chunk.text_sha256,
            "preprocessing_sha256": chunk.preprocessing_sha256,
        }
        results.append(Document(page_content=text, metadata=metadata))
    document_map(results)
    return results


def document_map(documents: list[Document]) -> dict[str, Document]:
    indexed = {}
    for doc in documents:
        key = doc.metadata["chunk_id"]
        if key in indexed:
            raise ValueError(f"Duplicate vector or BM25 ID: {key}")
        indexed[key] = doc
    return indexed


def verify_documents(actual: list[Document], expected: list[Document]) -> None:
    actual_by_id = document_map(actual)
    expected_by_id = document_map(expected)
    if list(actual_by_id) != list(expected_by_id):
        raise ValueError("Corpus membership or order differs from the intended subset")
    for key, result in actual_by_id.items():
        original = expected_by_id[key]
        if result.page_content != original.page_content or result.metadata != original.metadata:
            raise ValueError(f"Stored text or metadata differs for {key}")


def build_bm25(path: Path, documents: list[Document]) -> dict:
    began = perf_counter()
    tracemalloc.start()
    try:
        resource = BM25Retriever(documents)
        heap_current, heap_peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    duration = perf_counter() - began
    model = resource.bm25
    document_map(documents)
    if not isfinite(model.average_idf) or model.avgdl <= 0:
        raise ValueError("BM25 produced invalid statistics")
    state = {
        "schema_version": 1, "configuration": bm25_parameters(),
        "documents": [
            {"text": document.page_content, "metadata": document.metadata}
            for document in documents
        ],
        "statistics": {key: getattr(model, key) for key in BM25_FIELDS},
    }
    content = json.dumps(state, ensure_ascii=False, allow_nan=False).encode("utf-8")
    path.write_bytes(gzip.compress(content, mtime=0))
    rebuilt = load_bm25(path)
    verify_documents(rebuilt.documents, documents)
    if any(getattr(rebuilt.bm25, field) != getattr(model, field) for field in BM25_FIELDS):
        raise ValueError("Reloaded BM25 statistics differ from built model")
    return {"corpus_size": model.corpus_size, "vocabulary_size": len(model.idf),
            "avg_tokens_per_chunk": model.avgdl, "total_tokens": sum(model.doc_len),
            "bytes": path.stat().st_size, "initialization_seconds": duration,
            "python_heap_current_bytes": heap_current, "python_heap_peak_bytes": heap_peak,
            "memory_measurement": "tracemalloc during BM25 initialization (Python heap only)",
            "configuration": state["configuration"]}


def load_bm25(path: Path) -> BM25Retriever:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        payload = json.load(stream)
    if payload["schema_version"] != 1 or payload["configuration"] != bm25_parameters():
        raise ValueError("BM25 resource was built with another schema or configuration")
    documents = [Document(page_content=row["text"], metadata=row["metadata"])
                 for row in payload["documents"]]
    document_map(documents)
    fields = payload["statistics"]
    count = len(documents)
    if (set(fields) != set(BM25_FIELDS) or fields["corpus_size"] != count
            or len(fields["doc_len"]) != count or len(fields["doc_freqs"]) != count
            or fields["avgdl"] <= 0 or not isfinite(fields["average_idf"])
            or not all(isfinite(value) for value in fields["idf"].values())):
        raise ValueError("BM25 statistics do not match its documents")
    resource = BM25Retriever.__new__(BM25Retriever)
    model = BM25Okapi.__new__(BM25Okapi)
    model.k1, model.b, model.epsilon = BM25_K1, BM25_B, BM25_EPSILON
    model.tokenizer = None
    for key, value in fields.items():
        setattr(model, key, value)
    resource.documents, resource.bm25 = documents, model
    return resource


@contextmanager
def persistent_chroma(path: Path, allowed_root: Path):
    """Open only a versioned build/smoke path, with no Chroma telemetry."""
    root = allowed_root.resolve()
    if root not in path.resolve().parents:
        raise ValueError("Chroma path is outside the versioned index workspace")
    os.environ["ANONYMIZED_TELEMETRY"] = "False"
    import chromadb
    from chromadb.config import Settings

    client = chromadb.PersistentClient(
        path=str(path.resolve()), settings=Settings(anonymized_telemetry=False),
    )
    try:
        yield client
    finally:
        client.close()


def validate_dense(collection, documents: list[Document], cache: dict) -> None:
    expected = document_map(documents)
    if collection.count() != len(expected):
        raise ValueError("Dense collection count does not match the requested subset")
    if set(collection.get(include=[])["ids"]) != expected.keys():
        raise ValueError("Dense collection contains missing or cross-subset IDs")
    for batch in blocks(list(expected)):
        returned = collection.get(ids=batch, include=["documents", "metadatas", "embeddings"])
        ids = returned["ids"]
        vectors = validate_vectors(returned["embeddings"], len(batch))
        if len(ids) != len(batch) or set(ids) != set(batch):
            raise ValueError("Dense collection returned duplicate or unexpected IDs")
        for key, text, metadata, vector in zip(
            ids, returned["documents"], returned["metadatas"], vectors, strict=True
        ):
            doc = expected[key]
            if text != doc.page_content or metadata != doc.metadata:
                raise ValueError(f"Dense metadata or text differs for {key}")
            if not np.array_equal(vector, cache[metadata["text_sha256"]]):
                raise ValueError(f"Dense embedding differs from the validated cache: {key}")


def verify_chroma_sqlite(chroma_path: Path, *, repair_fts: bool = False) -> dict:
    """Check the closed SQLite file and optionally repair its derived FTS postings."""
    sqlite_path = (chroma_path / "chroma.sqlite3").resolve()
    file_uri = sqlite_path.as_uri()
    mode = "?mode=rw" if repair_fts else "?mode=ro&immutable=1"
    fts_error = "malformed inverted index for FTS5 table main.embedding_fulltext_search"
    rebuilt = False
    with closing(sqlite3.connect(file_uri + mode, uri=True)) as database:
        issues = database.execute("PRAGMA integrity_check").fetchall()
        if repair_fts and issues == [(fts_error,)]:
            with database:
                database.execute(
                    "INSERT INTO embedding_fulltext_search(embedding_fulltext_search) "
                    "VALUES ('rebuild')"
                )
                issues = database.execute("PRAGMA integrity_check").fetchall()
                if issues != [("ok",)]:
                    raise ValueError(f"Chroma SQLite FTS repair failed: {issues}")
            rebuilt = True
        if issues != [("ok",)]:
            raise ValueError(f"Chroma SQLite integrity check failed: {issues}")
    return {"integrity_check": "ok", "fts_rebuilt": rebuilt,
            "sqlite_version": sqlite3.sqlite_version}


def build_dense(path: Path, root: Path, name: str, documents: list[Document],
                cache: dict) -> dict:
    began = perf_counter()
    with persistent_chroma(path, root) as client:
        collection = client.create_collection(
            name, embedding_function=None, configuration={"hnsw": dict(HNSW)},
        )
        batch_size = min(BATCH, client.get_max_batch_size())
        for batch in blocks(documents, batch_size):
            collection.add(
                ids=[doc.metadata["chunk_id"] for doc in batch],
                documents=[doc.page_content for doc in batch],
                metadatas=[doc.metadata for doc in batch],
                embeddings=[cache[doc.metadata["text_sha256"]].tolist() for doc in batch],
            )
        validate_dense(collection, documents, cache)
        actual = collection.configuration["hnsw"]
        if any(actual.get(key) != value for key, value in HNSW.items()):
            raise ValueError("Effective HNSW settings differ from the requested settings")
    sqlite_integrity = verify_chroma_sqlite(path, repair_fts=True)
    persisted = collection_metadata(path, name)
    if persisted["distance_space"] != HNSW["space"] or any(
        persisted["hnsw"].get(key) != value for key, value in HNSW.items() if key != "space"
    ):
        raise ValueError("On-disk Chroma settings differ after close")
    return {"version": version("chromadb"), "collection_name": name, "hnsw": actual,
            "persisted_metadata": persisted, "insertion_batch_size": batch_size,
            "seconds": perf_counter() - began, "vector_count": len(documents),
            "sqlite_integrity": sqlite_integrity}


def index_manifest(*, release: Path, size: int, subset: dict, chunks: list,
                   embedding: dict, dense: dict, bm25: dict, files: dict,
                   elapsed: float, repository: Path) -> dict:
    members = subset["documents"]
    code_paths = (
        "app/benchmark_data/processing.py", "app/benchmark_data/embeddings_local.py",
        "app/benchmark_data/retrieval_indexes.py", "app/research_config.py",
        "app/retrieval/bm25_retriever.py", "app/retrieval/hybrid_retriever.py",
        "app/retrieval/dense_retriever.py", "app/benchmark_data/identifiers.py",
    )
    return {
        "schema_version": 1, "benchmark_version": release.name, "index_version": INDEX_VERSION,
        "subset": f"corpus-{size}", "paper_count": len(members),
        "subset_manifest_sha256": file_sha256(release / "subsets" / f"corpus-{size}.json"),
        "corpus_fingerprint": fingerprint(members),
        "pdf_sha256": {row["local_path"]: row["sha256"] for row in members},
        "document_ids": [row["document_id"] for row in members],
        "chunk_collection_fingerprint": fingerprint(chunks),
        "chunk_count": len(chunks), "embedding_configuration": embedding["configuration"],
        "embedding_configuration_fingerprint": embedding["configuration_fingerprint"],
        "embedding_cache_sha256": embedding["cache_sha256"],
        "chroma": dense, "bm25": bm25, "hybrid": HYBRID,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "git": git_state(repository),
        "code_sha256": {name: file_sha256(repository / name) for name in code_paths},
        "storage_path": (release / "indexes" / INDEX_VERSION / f"corpus-{size}").as_posix(),
        "file_sha256_after_clean_close": files, "build_seconds": elapsed,
        "insertion_order": "document SHA-256 lexical order, then page and chunk span",
        "validation_status": "passed",
        "bitwise_deterministic_hnsw": "not tested",
    }


def build_release(release: Path) -> Path:
    repo = Path(__file__).resolve().parents[2]
    directory = release / "indexes" / INDEX_VERSION
    lock = directory / ".index-build.lock"
    with lock.open("x", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    try:
        extraction, pages, chunks = load_extraction(release)
        source_manifest, subsets, _ = manifest_inputs(release)
        embed_manifest = json.loads((directory / "embedding-manifest.json").read_bytes())
        if (file_sha256(directory / CACHE_FILE) != embed_manifest["cache_sha256"]
                or embed_manifest["source_chunks_sha256"] !=
                extraction["content_hashes"]["chunks.json"]):
            raise ValueError("Embedding cache or input chunk fingerprint differs")
        cache, _ = read_cache(directory / CACHE_FILE, embed_manifest["configuration_fingerprint"])
        if set(cache) != {chunk.text_sha256 for chunk in chunks}:
            raise ValueError("Cache membership differs from the authoritative text set")
        for size, subset in subsets.items():
            began = perf_counter()
            members = {row["document_id"] for row in subset["documents"]}
            chosen = filter_chunks(chunks, members)
            published = json.loads((release / "extracted" / f"subset-{size}.json").read_bytes())
            ids = [row.chunk_id for row in chosen]
            if ids != published["chunk_ids"] or fingerprint(ids) != published["chunk_ids_sha256"]:
                raise ValueError("Subset chunk lists no longer match authoritative filtering")
            target = directory / f"corpus-{size}"
            if target.exists():
                record = json.loads((target / "index-manifest.json").read_bytes())
                files = file_inventory(target)
                del files["index-manifest.json"]
                if (files != record["file_sha256_after_clean_close"]
                        or record["chunk_collection_fingerprint"] != fingerprint(ids)
                        or record["embedding_cache_sha256"] != embed_manifest["cache_sha256"]
                        or record["validation_status"] != "passed"):
                    raise ValueError(f"Existing index differs from expected state: {target}")
                verify_chroma_sqlite(target / "chroma")
                print(f"Verified existing corpus-{size}; kept its published files", flush=True)
                continue
            docs = chunk_documents(chosen, pages, source_manifest)
            stage = Path(tempfile.mkdtemp(prefix=f".corpus-{size}-", dir=directory))
            bm25 = build_bm25(stage / BM25_FILE, docs)
            dense = build_dense(stage / "chroma", directory, f"academic-v1-corpus-{size}", docs, cache)
            files = file_inventory(stage)
            manifest = index_manifest(
                release=release, size=size, subset=subset, chunks=ids,
                embedding=embed_manifest, dense=dense, bm25=bm25, files=files,
                elapsed=perf_counter() - began, repository=repo,
            )
            atomic_json(stage / "index-manifest.json", manifest)
            stage.rename(target)
            print(f"Published corpus-{size}: {len(chosen)} validated vectors", flush=True)
        return directory
    finally:
        lock.unlink()
