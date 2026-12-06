"""Synthetic checks for corpus processing, cache identity and index isolation."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import numpy as np
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.benchmark_data.embeddings_local import (
    cache_fingerprint, populate_cache, read_cache, validate_vectors,
)
from app.benchmark_data.identifiers import make_chunk, make_page, text_sha256
from app.benchmark_data.index_pipeline import verify_ranked
from app.benchmark_data.processing import (
    filter_chunks, process_page, processing_config, recursive_spans,
)
from app.benchmark_data.retrieval_indexes import (
    build_bm25, index_manifest, load_bm25, validate_dense, verify_documents,
    verify_chroma_sqlite,
)
from app.retrieval.bm25_retriever import BM25Retriever


def document(key: str, text: str) -> Document:
    return Document(page_content=text, metadata={
        "chunk_id": key, "page_number": 1, "document_id": "paper-" + key,
        "text_sha256": text_sha256(text),
    })


class ExtractionTests(unittest.TestCase):
    def test_span_tracker_matches_reference_for_repeated_and_unbroken_text(self):
        fixtures = [
            " repeated word " * 200,
            "A" * 200 + "\n\n" + " repeated block " * 120,
            "U" * 2200,
            " \t\r\n " * 500,
            (" A\u00a0B equation x\u2009+ y\n" * 140) + "\nEnd",
        ]
        for text in fixtures:
            with self.subTest(length=len(text)):
                spans = recursive_spans(text)
                splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=150)
                self.assertEqual([text[a:b] for a, b in spans], splitter.split_text(text))
                self.assertEqual(spans, sorted(set(spans)))

    def test_exact_original_span_and_stable_page_identity(self):
        raw = "\t  Here is a formula α + β and a table. " + "test data " * 180 + "\n"
        config = processing_config()
        reference = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=150)
        blank = process_page("unrelated", "other.pdf", 1, " \n ", 0, config, reference)
        page, mapping, chunks = process_page("one", "one.pdf", 2, raw, 0, config, reference)
        self.assertEqual(blank[2], [])
        self.assertEqual(raw[mapping["original_start"]:mapping["original_end"]], page.text)
        a = mapping["original_start"]
        for chunk in chunks:
            source = raw[a + chunk.start:a + chunk.end]
            self.assertEqual(text_sha256(source), chunk.text_sha256)
            self.assertEqual(chunk, make_chunk(page, chunk.start, chunk.end, config))
        self.assertEqual(chunks, process_page("one", "renamed.pdf", 2, raw, 0, config, reference)[2])

    def test_subset_filter_keeps_authoritative_order_and_ids(self):
        config = processing_config()
        pages = [make_page(key, 1, "paragraph " + key) for key in ("b", "a", "c")]
        chunks = [make_chunk(page, 0, len(page.text), config) for page in pages]
        subset = filter_chunks(chunks, {"a", "b"})
        self.assertEqual(subset, chunks[:2])
        self.assertEqual(filter_chunks(subset, {"a"}), chunks[1:2])


class EmbeddingCacheTests(unittest.TestCase):
    def test_cache_separates_configuration_and_resumes_without_reencoding(self):
        config = {"dimension": 384, "batch_size": 1, "revision": "fixture"}
        texts = {text_sha256(text): text for text in ["One", "Two"]}
        calls = []

        def embed(batch):
            calls.append(tuple(batch))
            return np.ones((len(batch), 384), dtype=np.float32)

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cache.sqlite3"
            first = populate_cache(path, texts, config, embed, lambda batch: [4] * len(batch))
            second = populate_cache(path, texts, config, embed, lambda batch: [4] * len(batch))
            vectors, counts = read_cache(path, cache_fingerprint(config))
            self.assertEqual((first["new_embeddings"], second["new_embeddings"]), (2, 0))
            self.assertEqual(len(calls), 2)
            self.assertEqual(vectors.keys(), texts.keys())
            self.assertEqual(set(counts.values()), {4})
            with self.assertRaisesRegex(ValueError, "different configuration"):
                populate_cache(path, texts, {**config, "revision": "other"},
                               embed, lambda batch: [4] * len(batch))

    def test_dimension_invalid_numeric_or_overflow_are_rejected(self):
        for values in (
            np.ones((1, 383)), np.full((1, 384), np.nan), np.full((1, 384), np.inf),
            np.full((1, 384), 1e300), np.full((1, 384), "a"),
        ):
            with self.subTest(shape=values.shape, dtype=values.dtype):
                with self.assertRaises(ValueError):
                    validate_vectors(values, 1)


class FakeCollection:
    def __init__(self, documents, cache):
        self.documents = {doc.metadata["chunk_id"]: doc for doc in documents}
        self.cache = cache

    def count(self):
        return len(self.documents)

    def get(self, ids=None, include=None):
        if ids is None:
            return {"ids": list(self.documents)}
        docs = [self.documents[key] for key in ids]
        return {
            "ids": ids, "documents": [doc.page_content for doc in docs],
            "metadatas": [doc.metadata for doc in docs],
            "embeddings": np.array([self.cache[doc.metadata["text_sha256"]] for doc in docs]),
        }


class IndexTests(unittest.TestCase):
    def test_sqlite_validation_is_read_only_by_default(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "chroma.sqlite3"
            with closing(sqlite3.connect(path)) as database, database:
                database.execute(
                    "CREATE VIRTUAL TABLE embedding_fulltext_search "
                    "USING fts5(string_value, tokenize='trigram')"
                )
                database.execute(
                    "INSERT INTO embedding_fulltext_search VALUES (?)",
                    ("full text\x00with a retained NUL",),
                )
            original = path.read_bytes()
            result = verify_chroma_sqlite(root)
            self.assertEqual(result["integrity_check"], "ok")
            self.assertFalse(result["fts_rebuilt"])
            self.assertEqual(path.read_bytes(), original)

    def setUp(self):
        self.a = document("a", "alpha one")
        self.b = document("b", "beta two")
        self.c = document("c", "gamma three")
        self.cache = {doc.metadata["text_sha256"]: np.ones(384, dtype=np.float32)
                      for doc in (self.a, self.b, self.c)}

    def test_dense_verification_rejects_contamination_and_stored_text_changes(self):
        expected = [self.a, self.b]
        validate_dense(FakeCollection(expected, self.cache), expected, self.cache)
        with self.assertRaisesRegex(ValueError, "cross-subset"):
            validate_dense(FakeCollection([self.a, self.c], self.cache), expected, self.cache)
        corrupted = Document(page_content="other words", metadata=self.a.metadata)
        with self.assertRaisesRegex(ValueError, "Dense metadata or text differs"):
            validate_dense(FakeCollection([corrupted, self.b], self.cache), expected, self.cache)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate_dense(FakeCollection(expected, self.cache), [self.a, self.a], self.cache)

    def test_dense_verification_rejects_changed_vector(self):
        actual = dict(self.cache)
        actual[self.a.metadata["text_sha256"]] = np.zeros(384, dtype=np.float32)
        with self.assertRaisesRegex(ValueError, "embedding differs"):
            validate_dense(FakeCollection([self.a], actual), [self.a], self.cache)

    def test_persisted_bm25_preserves_scores_and_subset_specific_idf(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bm25.json.gz"
            documents = [self.a, self.b, self.c]
            stats = build_bm25(path, documents)
            restored = load_bm25(path)
            verify_documents(restored.documents, documents)
            fresh = BM25Retriever(documents)
            np.testing.assert_array_equal(restored.bm25.get_scores(["alpha", "beta"]),
                                          fresh.bm25.get_scores(["alpha", "beta"]))
            self.assertNotEqual(restored.bm25.idf["alpha"],
                                BM25Retriever([self.a, self.b]).bm25.idf["alpha"])
            self.assertEqual(stats["configuration"]["epsilon"], 0.25)

    def test_smoke_ranking_validation_and_duplicate_detection(self):
        expected = {"a": self.a, "b": self.b}
        ranking = verify_ranked([(self.a, 0.2), (self.b, 0.4)], expected,
                                ascending=True, k=2)
        self.assertEqual(len(ranking), 2)
        with self.assertRaisesRegex(ValueError, "duplicates"):
            verify_ranked([(self.a, 0.2), (self.a, 0.4)], expected, ascending=True, k=2)
        with self.assertRaisesRegex(ValueError, "Nonfinite"):
            verify_ranked([(self.a, float("nan"))], expected, ascending=True, k=1)

    def test_index_manifest_binds_storage_source_and_file_hashes(self):
        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            release = Path(folder) / "fixture"
            subset_path = release / "subsets" / "corpus-10.json"
            subset_path.parent.mkdir(parents=True)
            subset_path.write_text("{}", encoding="utf-8")
            untouched = release.parent / "historical.sqlite3"
            untouched.write_bytes(b"unchanged")
            before = untouched.read_bytes()
            member = {"document_id": "paper-a", "local_path": "source/pdfs/one.pdf",
                      "sha256": "source"}
            with patch("app.benchmark_data.retrieval_indexes.git_state",
                       return_value={"commit": "fixture", "dirty": True}):
                result = index_manifest(
                    release=release, size=10, subset={"documents": [member]}, chunks=["a"],
                    embedding={"configuration": {}, "configuration_fingerprint": "config",
                               "cache_sha256": "embeddings"},
                    dense={"vector_count": 1}, bm25={"corpus_size": 1},
                    files={"chroma/chroma.sqlite3": "hash"}, elapsed=0.5, repository=repo,
                )
            self.assertEqual(result["chunk_count"], 1)
            self.assertEqual(result["validation_status"], "passed")
            self.assertEqual(result["embedding_cache_sha256"], "embeddings")
            self.assertEqual(untouched.read_bytes(), before)
