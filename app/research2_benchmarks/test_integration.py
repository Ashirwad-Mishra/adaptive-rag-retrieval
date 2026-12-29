import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile

from .datasets import (Provenance, Record, Reference, Unit, complete_coverage, musique_records,
                       qasper_reference, records)
from .retrieval import Block, BudgetExceeded, Engine, PROBE, QueryBudget, QueryExecution, pack, retrieve, training_request


class SchemaTests(unittest.TestCase):
    def test_alternatives_are_not_unioned_and_partial_groups_are_excluded(self):
        row = Record("q", "qasper", "train", "question?", (),
                     (Reference("1", "boolean", ("yes",), ("a", "b")),
                      Reference("2", "extractive", ("x",), ("c",)),
                      Reference("3", "abstractive", ("x",), ("d",), ("unmapped_text",))),
                     Provenance("archive", "member", "q"))
        self.assertTrue(complete_coverage(row.evidence_groups, ["c"]))
        self.assertTrue(complete_coverage(row.evidence_groups, ["a", "b"]))
        self.assertFalse(complete_coverage(row.evidence_groups, ["a", "d"]))
        self.assertIsNone(complete_coverage((frozenset(),), []))

    def test_mixed_answerability_and_ambiguous_mapping(self):
        ref = qasper_reference({"annotation_id": 1, "answer": {"unanswerable": False,
                                "yes_no": False, "extractive_spans": [], "free_form_answer": "",
                                "evidence": ["foo", "dup", "FLOAT SELECTED: fig", "absent"]}},
                               {"foo": ["a"], "dup": ["b", "c"]}, {})
        self.assertEqual(ref.answers, ("no",))
        self.assertEqual(ref.evidence, ("a",))
        self.assertEqual(ref.issues, ("ambiguous_text", "non_text_float", "unmapped_text"))
        self.assertFalse(ref.group)

    def test_unlabelled_test_retains_unknown_labels(self):
        with TemporaryDirectory() as tmp:
            with zipfile.ZipFile(Path(tmp) / "musique_data_v1.0.zip", "w") as release:
                release.writestr("data/musique_ans_v1.0_test.jsonl", json.dumps(
                    {"id": "a", "question": "q", "paragraphs": [
                        {"idx": 3, "title": "Article", "paragraph_text": "text"}
                    ]}
                ))
            row, = musique_records(Path(tmp), "test")
            self.assertEqual(row.answerability, "unknown")
            self.assertEqual(row.references, ())
            self.assertEqual(row.evidence_groups, ())

    def test_invalid_partition_rejected(self):
        with self.assertRaises(ValueError):
            records("qasper", "heldout")


class FakeDense:
    def __init__(self, documents):
        self.documents = tuple(reversed(documents))
        self.calls = []

    def similarity_search_with_score(self, query, k):
        self.calls.append((query, k))
        return list(zip(self.documents[:k], range(k), strict=True))


class ResourceTests(unittest.TestCase):
    def setUp(self):
        units = tuple(Unit(f"doc:p{i:02}", "p", f"alpha {i}") for i in range(20))
        self.row = Record("q", "qasper", "train", "alpha?", units, (), Provenance("a", "m", "q"), "p")
        self.request = training_request(self.row, "qasper-document")
        self.engine = Engine(self.request, FakeDense)

    def test_protected_partitions_and_corpus_scope(self):
        holdout = replace(self.row, partition="test")
        for part in ("test", "dev"):
            with self.assertRaises(ValueError):
                training_request(replace(self.row, partition=part), "qasper-document")
        with self.assertRaises(ValueError):
            training_request(self.row, "qasper-corpus", (self.row, holdout))
        corp = training_request(self.row, "qasper-corpus", (self.row, self.row))
        self.assertEqual(len(corp.units), len(self.row.units))
        with self.assertRaises(ValueError):
            retrieve(corp, self.engine, "S", Block(), len)

    def test_all_actions_depths_credits_and_probe_reuse(self):
        expected = {"S": (1, 5), "E": (2, 20), "C": (2, 15), "H": (3, 25)}
        for action, (starts, rows) in expected.items():
            with self.subTest(action=action):
                block = Block()
                result = retrieve(self.request, self.engine, action, block, len)
                self.assertEqual((len(result.calls), result.rows), (starts, rows))
                self.assertEqual(result.calls[0], PROBE)
                self.assertEqual(block.remaining, 51 - starts)
                self.assertLessEqual(result.packed_tokens, 512)
                self.assertEqual(result.error_stage, None)
        s = retrieve(self.request, self.engine, "S", Block(), len)
        c = retrieve(self.request, self.engine, "C", Block(), len)
        self.assertEqual(c.ranking[:len(s.ranking)], s.ranking)
        self.assertEqual(len(c.ranking), len(set(c.ranking)))

    def test_short_lists_and_token_accounting(self):
        row = replace(self.row, units=self.row.units[:2])
        request = training_request(row, "qasper-document")
        result = retrieve(request, Engine(request, FakeDense), "H", Block(), len)
        self.assertEqual(result.rows, 6)
        self.assertEqual(len(result.calls), 3)
        from langchain_core.documents import Document
        docs = [Document(page_content="x"*900, metadata={"chunk_id": "big"}),
                Document(page_content='escaped "text"\n', metadata={"chunk_id": "small"})]
        ids, text, n = pack(docs, len)
        self.assertEqual(ids, ("small",))
        self.assertEqual(n, len(text))
        self.assertEqual(json.loads(text)[0]["text"], docs[1].page_content)

    def test_budget_rejects_before_optional_and_rejects_probe_replay(self):
        block = Block(2)
        budget = QueryBudget(block)
        with self.assertRaises(BudgetExceeded):
            budget.run(("dense", 10), lambda *_: ())
        budget.run(PROBE, lambda *_: (), probe=True)
        with self.assertRaises(BudgetExceeded):
            budget.run(PROBE, lambda *_: (), probe=True)
        with self.assertRaises(BudgetExceeded):
            budget.admit((("bm25", 10), ("dense", 10)))
        budget.run(("dense", 10), lambda *_: ())
        self.assertEqual(block.remaining, 0)
        with self.assertRaises(BudgetExceeded):
            budget.run(("dense", 10), lambda *_: ())

    def test_probe_exposes_feasible_actions_and_single_terminal_receipt(self):
        execution = QueryExecution(self.request, self.engine, Block(2))
        probe = execution.start()
        self.assertEqual(execution.feasible(), ("S", "E", "C"))
        with self.assertRaises(BudgetExceeded):
            execution.finish("H", len)
        result = execution.finish("S", len)
        self.assertEqual(result.ranking, tuple(doc.metadata["chunk_id"] for doc in probe.ranking))
        with self.assertRaises(ValueError):
            execution.start()
        with self.assertRaises(ValueError):
            execution.finish("S", len)

    def test_failed_attempt_is_charged_and_falls_back_to_probe(self):
        def broken(_):
            raise RuntimeError("Unavailable")
        engine = Engine(self.request, broken)
        probe = retrieve(self.request, engine, "S", Block(), len)
        block = Block()
        failed = retrieve(self.request, engine, "H", block, len)
        self.assertEqual(failed.error_stage, "followup")
        self.assertEqual(failed.ranking, probe.ranking)
        self.assertEqual(failed.calls, (PROBE, ("bm25", 10), ("dense", 10)))
        self.assertEqual((block.remaining, failed.rows), (48, 15))


if __name__ == "__main__":
    unittest.main()
