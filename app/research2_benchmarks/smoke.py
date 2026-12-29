"""Bounded training-only smoke test using disposable indexes and cached MiniLM."""

import argparse
from contextlib import closing
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from app.benchmark_data.embeddings_local import local_embedder
from app.benchmark_data.retrieval_indexes import persistent_chroma

from .datasets import complete_coverage, records
from .windows_memory import physical_memory, process_memory
from .retrieval import Block, Engine, FOLLOWUPS, identifier, retrieve, training_request


class ScopedChroma:
    def __init__(self, client, documents, embedder):
        self.documents = {identifier(doc): doc for doc in documents}
        self.embedder = embedder
        existing = client.get_or_create_collection("research2_scope_v1",
                                                   configuration={"hnsw": {"space": "l2"}})
        if existing.count():
            raise ValueError("Expected an empty disposable collection")
        self.collection = existing
        for offset in range(0, len(documents), 32):
            batch = documents[offset:offset + 32]
            self.collection.add(ids=[identifier(doc) for doc in batch],
                                embeddings=embedder.embed_documents([doc.page_content for doc in batch]))
        if set(self.collection.get(include=[])["ids"]) != self.documents.keys():
            raise ValueError("Dense collection membership differs from request scope")

    def similarity_search_with_score(self, query, k):
        result = self.collection.query(query_embeddings=[self.embedder.embed_query(query)],
                                       n_results=k, include=["distances"])
        return [(self.documents[i], distance) for i, distance in zip(
            result["ids"][0], result["distances"][0], strict=True
        )]


def smoke(root, output):
    before = physical_memory()
    if before.available < 2 * 1024**3:
        raise RuntimeError("Smoke requires at least 2 GiB free RAM")
    started = perf_counter()
    embedder, config, _, initialization_s = local_embedder()
    tokenizer = embedder._client.tokenizer

    def count_tokens(text):
        return len(tokenizer.encode(text, add_special_tokens=True, truncation=False, verbose=False))

    with closing(records("qasper", "train")) as source:
        q = next(source)
        second = next(row for row in source if row.source_document_id != q.source_document_id)
    with closing(records("musique-ans", "train")) as source:
        m = next(source)
    checks = []
    for row, request in (
        (q, training_request(q, "qasper-document")),
        (q, training_request(q, "qasper-corpus", (q, second))),
        (m, training_request(m, "musique-supplied")),
    ):
        with TemporaryDirectory(prefix="smoke-", dir=root) as scratch:
            base = Path(scratch)
            with persistent_chroma(base / "chroma", base) as client:
                engine = Engine(request, lambda docs: ScopedChroma(client, docs, embedder))
                for action in FOLLOWUPS:
                    result = retrieve(request, engine, action, Block(), count_tokens)
                    if result.error_stage or result.packed_tokens > 512:
                        raise RuntimeError(f"Smoke failed at {request.scope}/{action}/{result.error_stage}")
                    if not result.packed_ids or not set(result.packed_ids) <= {u.id for u in request.units}:
                        raise RuntimeError("Smoke packed nothing or escaped the request scope")
                    assert result.packed_tokens == count_tokens(result.evidence)
                    checks.append(dict(scope=request.scope, action=action, partition=row.partition,
                                       question_id=row.id, supplied_candidate_count=len(request.units),
                                       backend_starts=len(result.calls), returned_rows=result.rows,
                                       packed_units=len(result.packed_ids), packed_tokens=result.packed_tokens,
                                       coverage_defined=complete_coverage(row.evidence_groups, result.packed_ids)
                                       is not None))
    record = dict(checks=checks, model=config, load_seconds=initialization_s,
                  elapsed_s=perf_counter() - started, physical_ram_bytes=before.total,
                  available_ram_before_bytes=before.available,
                  available_ram_after_bytes=physical_memory().available,
                  final_rss_bytes=process_memory().current,
                  peak_working_set_bytes=process_memory().peak,
                  python=__import__("sys").version.split()[0],
                  dependencies={name: version(name) for name in ("rank-bm25", "chromadb", "langchain-core")})
    with output.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(f"{len(checks)} successful training-only action checks in {record['elapsed_s']:.2f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    smoke(args.output.parent, args.output)
