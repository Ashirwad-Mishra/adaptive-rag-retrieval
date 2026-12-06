"""Offline embedding and a versioned content-addressed float32 cache."""

import json
import os
import sqlite3
from collections import Counter
from contextlib import closing
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import numpy as np

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.identifiers import file_sha256, fingerprint, text_sha256
from app.benchmark_data.processing import INDEX_VERSION, load_extraction
from app.evaluation.run_manifest import hardware_info
from app.research_config import EMBEDDING_MODEL

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
DIMENSION = 384
BATCH_SIZE = 32
CACHE_FILE = "embedding-cache.sqlite3"


def offline_environment() -> None:
    os.environ.update(
        HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1",
        ANONYMIZED_TELEMETRY="False",
    )


def local_embedder() -> tuple:
    """Load the exact cached commit path through the existing embedding wrapper."""
    offline_environment()
    import torch
    from huggingface_hub.constants import HF_HUB_CACHE
    from langchain_huggingface import HuggingFaceEmbeddings

    start = perf_counter()
    snapshot = (Path(HF_HUB_CACHE) /
                "models--sentence-transformers--all-MiniLM-L6-v2" /
                "snapshots" / REVISION)
    required = ("config.json", "modules.json", "model.safetensors",
                "tokenizer.json", "sentence_bert_config.json")
    if not all((snapshot / part).is_file() for part in required):
        raise FileNotFoundError(f"Required offline model snapshot is incomplete: {snapshot}")
    if snapshot.resolve().name != REVISION:
        raise ValueError("Local snapshot directory does not resolve to the pinned revision")
    model_hashes = {
        path.relative_to(snapshot).as_posix(): file_sha256(path)
        for path in sorted(snapshot.rglob("*"))
        if path.is_file() and path.name not in ("README.md", ".gitattributes")
    }
    embedding = HuggingFaceEmbeddings(
        model_name=str(snapshot.resolve()), model_kwargs={"local_files_only": True},
        encode_kwargs={"batch_size": BATCH_SIZE, "precision": "float32",
                       "normalize_embeddings": False},
    )
    model = embedding._client
    dimension = model.get_sentence_embedding_dimension()
    if dimension != DIMENSION:
        raise ValueError(f"Expected {DIMENSION} dimensions, model reported {dimension}")
    device = str(model.device)
    modules = [module.__class__.__name__ for module in model.children()]
    config = {
        "model": EMBEDDING_MODEL, "model_revision": REVISION,
        "snapshot_artifact_sha256": model_hashes,
        "revision_resolution": "loaded directly by locally cached snapshot directory",
        "dimension": dimension, "device": device, "batch_size": BATCH_SIZE,
        "precision": "float32", "parameter_dtype": str(next(model.parameters()).dtype),
        "encode_normalize_embeddings": False, "model_modules": modules,
        "model_normalize_module": "Normalize" in modules,
        "embedding_input_transform": "replace line-feed characters with spaces",
        "max_sequence_tokens_including_special_tokens": model.max_seq_length,
        "torch_threads": torch.get_num_threads(),
        "torch_interop_threads": torch.get_num_interop_threads(),
        "dependencies": {name: version(name) for name in (
            "langchain-huggingface", "sentence-transformers", "transformers",
            "torch", "numpy", "tokenizers", "safetensors",
        )},
    }
    def lengths(texts: list[str]) -> list[int]:
        tokens = model.tokenizer(
            [text.replace("\n", " ") for text in texts], add_special_tokens=True,
            truncation=False, padding=False, verbose=False,
        )
        return [len(ids) for ids in tokens["input_ids"]]

    return embedding, config, lengths, perf_counter() - start


def validate_vectors(values: object, count: int, dimension: int = DIMENSION) -> np.ndarray:
    vectors = np.asarray(values)
    if vectors.shape != (count, dimension) or vectors.dtype.kind not in ("f", "i", "u"):
        raise ValueError(f"Expected {count} real vectors of dimension {dimension}")
    if not np.isfinite(vectors).all():
        raise ValueError("Embedding contains NaN or infinite values")
    with np.errstate(over="raise", invalid="raise"):
        try:
            packed = vectors.astype("<f4", copy=False)
        except FloatingPointError as exc:
            raise ValueError("Embedding cannot be represented in float32") from exc
    return packed


def cache_fingerprint(config: dict) -> str:
    return fingerprint(config)


def populate_cache(db: Path, texts: dict[str, str], config: dict, embed, lengths) -> dict:
    """Commit completed batches and resume only under the identical configuration."""
    identity = cache_fingerprint(config)
    started = perf_counter()
    dimension = config["dimension"]
    batch_size = config["batch_size"]
    norm_min, norm_max = float("inf"), 0.0
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS configuration (fingerprint TEXT PRIMARY KEY)")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS vectors ("
            "content_hash TEXT PRIMARY KEY, tokens INTEGER NOT NULL, vector BLOB NOT NULL)"
        )
        existing_config = conn.execute("SELECT fingerprint FROM configuration").fetchall()
        if not existing_config:
            conn.execute("INSERT INTO configuration VALUES (?)", (identity,))
            conn.commit()
        elif existing_config != [(identity,)]:
            raise ValueError("Cannot reuse embeddings from a different configuration")

        prior = {row[0] for row in conn.execute("SELECT content_hash FROM vectors")}
        if prior - texts.keys():
            raise ValueError("Cache includes content outside the authoritative collection")
        missing = [key for key in texts if key not in prior]
        for index in range(0, len(missing), batch_size):
            keys = missing[index:index + batch_size]
            batch = [texts[key] for key in keys]
            if any(text_sha256(text) != key for key, text in zip(keys, batch, strict=True)):
                raise ValueError("Embedding input text hash does not match its cache key")
            counts = lengths(batch)
            if len(counts) != len(keys) or any(n < 1 for n in counts):
                raise ValueError("Tokenizer did not return one valid length per chunk")
            matrix = validate_vectors(embed(batch), len(keys), dimension)
            conn.executemany("INSERT INTO vectors VALUES (?, ?, ?)", (
                (key, count, vector.tobytes())
                for key, count, vector in zip(keys, counts, matrix, strict=True)
            ))
            conn.commit()
            if (index // batch_size + 1) % 20 == 0:
                print(f"Embedded {min(len(missing), index + batch_size)}/{len(missing)} "
                      "unique missing texts", flush=True)
        for _, tokens, blob in conn.execute("SELECT content_hash, tokens, vector FROM vectors"):
            if tokens < 1:
                raise ValueError("Invalid cached token count")
            vector = validate_vectors(np.frombuffer(blob, dtype="<f4")[None, :], 1, dimension)
            norm = float(np.linalg.norm(vector[0]))
            norm_min, norm_max = min(norm_min, norm), max(norm_max, norm)
        token_counts = dict(conn.execute("SELECT content_hash, tokens FROM vectors"))
    return {
        "configuration_fingerprint": identity,
        "unique_cached_texts": len(token_counts),
        "reused_preexisting_vectors": len(prior), "new_embeddings": len(missing),
        "token_counts": token_counts, "runtime_seconds": perf_counter() - started,
        "observed_vector_l2_norm_range": [norm_min, norm_max],
    }


def read_cache(path: Path, configuration_fingerprint: str) -> tuple[dict, dict]:
    uri = path.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        if conn.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Embedding SQLite cache failed integrity check")
        if conn.execute("SELECT fingerprint FROM configuration").fetchall() != [
            (configuration_fingerprint,)
        ]:
            raise ValueError("Embedding cache configuration fingerprint differs")
        vectors, tokens = {}, {}
        for key, count, blob in conn.execute("SELECT content_hash, tokens, vector FROM vectors"):
            vectors[key] = validate_vectors(np.frombuffer(blob, dtype="<f4")[None, :], 1)[0]
            tokens[key] = count
    return vectors, tokens


def embed_release(release: Path) -> Path:
    directory = release / "indexes" / INDEX_VERSION
    directory.mkdir(parents=True, exist_ok=True)
    report_path = directory / "embedding-manifest.json"
    cache = directory / CACHE_FILE
    lock = directory / ".embedding.lock"
    with lock.open("x", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    try:
        if report_path.exists() or cache.exists():
            raise FileExistsError(f"Embedding cache is already published: {directory}")
        extraction, pages, chunks = load_extraction(release)
        by_location = {(page.document_id, page.page_number): page.text for page in pages}
        texts = {chunk.text_sha256: by_location[chunk.document_id, chunk.page_number][
            chunk.start:chunk.end] for chunk in chunks}
        provider, config, lengths, initialization = local_embedder()
        partial = directory / "embedding-cache.partial.sqlite3"
        stats = populate_cache(partial, texts, config, provider.embed_documents, lengths)
        token_counts = stats.pop("token_counts")
        token_limit = config["max_sequence_tokens_including_special_tokens"]
        frequency = Counter(chunk.text_sha256 for chunk in chunks)
        over = [key for key, count in token_counts.items() if count > token_limit]
        report = {
            "benchmark_version": release.name, "index_version": INDEX_VERSION,
            "configuration": config, "hardware": hardware_info(),
            "source_chunks_sha256": extraction["content_hashes"]["chunks.json"],
            "model_initialization_seconds": initialization, "chunks": len(chunks),
            **stats, "duplicate_content_reuses": len(chunks) - len(texts),
            "unique_texts_above_token_limit": len(over),
            "chunks_above_token_limit": sum(frequency[key] for key in over),
            "maximum_untruncated_input_tokens": max(token_counts.values()),
            "cache_file": CACHE_FILE, "cache_file_bytes": partial.stat().st_size,
            "cache_sha256": file_sha256(partial), "validation_status": "passed",
        }
        partial.rename(cache)
        atomic_json(report_path, report)
        return report_path
    finally:
        lock.unlink()
