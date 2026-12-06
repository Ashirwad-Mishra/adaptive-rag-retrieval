"""Live retrieval on disposable Chroma copies with durable per-job checkpoints."""

from contextlib import closing, contextmanager
from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path
from shutil import copytree
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from app.adaptive.query_features import preprocess_query
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.retrieval_indexes import BM25_FILE, file_inventory, load_bm25, persistent_chroma
from app.research_config import HYBRID_BM25_K, HYBRID_DENSE_K, RRF_CONSTANT
from app.retrieval.hybrid_retriever import HybridRetriever

STRATEGIES = ("dense", "bm25", "hybrid")
SEARCH = {
    "independent-top5": (5, HYBRID_DENSE_K, HYBRID_BM25_K),
    "independent-top20-expanded-hybrid": (20, 20, 20),
}
SEMANTICS = {
    "dense": "chroma_hnsw_squared_l2_distance_lower_is_better",
    "bm25": "bm25okapi_raw_score_higher_is_better",
    "hybrid": "reciprocal_rank_fusion_score_higher_is_better",
}


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class Job:
    purpose: str
    corpus: int
    question_id: str
    question_version: str
    partition: str
    strategy: str
    configuration: str
    repetition: int = 0


def job_id(job: Job) -> str:
    return fingerprint(vars(job))


class Checkpoint:
    """Each observation and its completion marker are one committed row."""

    def __init__(self, database: sqlite3.Connection, job_plan_fingerprint: str):
        self.database = database
        with database:
            database.execute("CREATE TABLE IF NOT EXISTS plan (id INTEGER PRIMARY KEY CHECK (id=0), digest TEXT)")
            database.execute("CREATE TABLE IF NOT EXISTS observations (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            database.execute("INSERT OR IGNORE INTO plan VALUES (0, ?)", (job_plan_fingerprint,))
        if database.execute("SELECT digest FROM plan WHERE id=0").fetchone() != (job_plan_fingerprint,):
            raise ValueError("Checkpoint belongs to a different execution plan")

    def get(self, job: Job) -> dict | None:
        row = self.database.execute("SELECT payload FROM observations WHERE id=?", (job_id(job),)).fetchone()
        if row is None:
            return None
        observation = json.loads(row[0])
        if (observation.get("job_id") != job_id(job) or observation.get("job") != vars(job)
                or canonical(observation) != row[0]):
            raise ValueError("Checkpoint observation does not match its job or serialization")
        return observation

    def collect(self, job: Job, execute) -> tuple[dict, bool]:
        if job.partition not in {"train", "validation"}:
            raise ValueError("Held-out retrieval is prohibited")
        self.database.execute("BEGIN IMMEDIATE")
        try:
            existing = self.get(job)
            if existing is not None:
                self.database.commit()
                return existing, True
            result = execute(job)
            payload = {**result, "job": vars(job), "job_id": job_id(job)}
            self.database.execute("INSERT INTO observations VALUES (?, ?)", (job_id(job), canonical(payload)))
            self.database.commit()
        except BaseException:
            self.database.rollback()
            raise
        return payload, False

    def count(self) -> int:
        return self.database.execute("SELECT count(*) FROM observations").fetchone()[0]


def connect_checkpoint(path: Path, plan: str):
    @contextmanager
    def opened():
        with closing(sqlite3.connect(path, timeout=60)) as db:
            db.execute("PRAGMA synchronous=FULL")
            yield Checkpoint(db, plan)
    return opened()


@contextmanager
def open_index(folder: Path, embedder, manifest: dict):
    original = file_inventory(folder)
    if {k: v for k, v in original.items() if k != "index-manifest.json"} != manifest["file_sha256_after_clean_close"]:
        raise ValueError("Archived index does not match its manifest")
    started = perf_counter_ns()
    bm25 = load_bm25(folder / BM25_FILE)
    with TemporaryDirectory(prefix="phase4d-index-") as scratch:
        parent = Path(scratch)
        copied = parent / "chroma"
        copytree(folder / "chroma", copied)
        if file_inventory(copied) != file_inventory(folder / "chroma"):
            raise ValueError("Disposable copy differs from the archived index")
        with persistent_chroma(copied, parent) as client:
            collection = client.get_collection(manifest["chroma"]["collection_name"], embedding_function=None)
            engine = RetrievalEngine(collection, bm25, embedder, manifest,
                                     file_sha256(folder / "index-manifest.json"))
            initialization = perf_counter_ns() - started
            yield engine, initialization
    if file_inventory(folder) != original:
        raise ValueError("Original index inventory changed")


class RetrievalEngine:
    def __init__(self, collection, bm25, embedder, manifest: dict, index_sha256: str):
        self.collection, self.bm25, self.embedder = collection, bm25, embedder
        self.documents = {doc.metadata["chunk_id"]: doc for doc in bm25.documents}
        self.manifest, self.index_sha256 = manifest, index_sha256
        self.identifiers = frozenset(self.documents)
        if (len(self.identifiers) != len(bm25.documents) or collection.count() != manifest["chunk_count"]
                or self.identifiers != set(collection.get(include=[])["ids"])):
            raise ValueError("Dense and BM25 corpus memberships differ")
        self.hybrid = HybridRetriever(bm25.documents, None, rrf_k=RRF_CONSTANT, bm25_retriever=bm25)

    def execute(self, job: Job, query: str) -> dict:
        if job.strategy not in STRATEGIES:
            raise ValueError("Unknown retrieval strategy")
        k, dense_k, bm25_k = SEARCH[job.configuration]
        durations = dict.fromkeys(("embedding_ns", "dense_index_ns", "bm25_ns", "fusion_ns"), 0)
        calls = dict.fromkeys(("embedding", "dense", "bm25", "fusion"), 0)
        ranking = []
        stage = "query_preparation"
        error = None
        query = preprocess_query(query).text

        def measure(name, key, operation):
            nonlocal stage
            stage = key
            calls[key] += 1
            start = perf_counter_ns()
            try:
                return operation()
            finally:
                durations[name] += perf_counter_ns() - start

        start = perf_counter_ns()
        try:
            if job.strategy in {"dense", "hybrid"}:
                vector = measure("embedding_ns", "embedding", lambda: self.embedder.embed_query(query))
                depth = k if job.strategy == "dense" else dense_k
                if len(vector) != 384 or not all(isfinite(value) for value in vector):
                    raise ValueError("Invalid query embedding")
                dense = measure("dense_index_ns", "dense", lambda: self.collection.query(
                    query_embeddings=[vector], n_results=min(depth, len(self.documents)),
                    include=["distances"],
                ))
                stage = "dense_results"
                dense_rank = list(zip(dense["ids"][0], dense["distances"][0], strict=True))
                validate_ranking(dense_rank, self.identifiers, depth, ascending=True)
                ranking = dense_rank
            if job.strategy in {"bm25", "hybrid"}:
                depth = k if job.strategy == "bm25" else bm25_k
                lexical = measure("bm25_ns", "bm25", lambda: self.bm25.retrieve(query, k=depth))
                stage = "bm25_results"
                ranking = ranked(lexical)
                validate_ranking(ranking, self.identifiers, depth, ascending=False)
            if job.strategy == "hybrid":
                candidates = [self.documents[key] for key, _ in dense_rank]
                merged = measure("fusion_ns", "fusion", lambda: self.hybrid.fuse(candidates, lexical, k))
                ranking = ranked(merged)
            stage = "final_ranking"
            validate_ranking(ranking, self.identifiers, k, ascending=job.strategy == "dense")
        except Exception as failure:
            ranking = []
            error = {"stage": stage, "type": type(failure).__name__}
        wall = perf_counter_ns() - start
        results = []
        for rank, (key, score) in enumerate(ranking, 1):
            metadata = self.documents[key].metadata
            results.append({"rank": rank, "chunk_id": key, "score": float(score),
                            **{field: metadata[field] for field in
                               ("document_id", "source", "page_number", "start", "end")}})
        return {"index_manifest_sha256": self.index_sha256, "corpus_fingerprint": self.manifest["corpus_fingerprint"],
                "requested_depth": k, "hybrid_candidate_depths": {"dense": dense_k, "bm25": bm25_k}
                if job.strategy == "hybrid" else None, "score_semantics": SEMANTICS[job.strategy],
                "ranked": results, "calls": calls, "timings_ns": {**durations, "retrieval_wall_ns": wall},
                "error": error, "empty_result": not results and error is None}


def ranked(hits: list[dict]) -> list[tuple]:
    return [(hit["document"].metadata["chunk_id"], hit["score"]) for hit in hits]


def validate_ranking(rows: list[tuple], members: frozenset, k: int, *, ascending: bool) -> None:
    ids = {key for key, _ in rows}
    scores = [float(score) for _, score in rows]
    if (len(rows) > k or len(ids) != len(rows) or not ids <= members or not all(map(isfinite, scores))
            or scores != sorted(scores, reverse=not ascending)):
        raise ValueError("Invalid membership, scores, or ordering in ranking")
