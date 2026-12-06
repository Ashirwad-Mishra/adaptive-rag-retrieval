"""Synthetic integration, checkpoint safety, and runtime packing regressions."""

from pathlib import Path
from tempfile import TemporaryDirectory
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from app.adaptive.query_routing import FixedRouter, Strategy
from app.benchmark_data.identifiers import fingerprint
from app.evaluation.e2e_metrics import Judgment, population_semantics, score_answer
from app.evaluation.e2e_prepared import (
    SYSTEMS, OriginalExecutionFailure, PreparedRunner, Question, RunConfig, citation_probe,
)
from app.evaluation.future_e2e_batch import ObservableOriginal, prepare_registry
from app.evaluation.provider_checkpoint import (
    Budget, CheckpointBlocked, DefinitelyNotSent, ModelSettings, Reply, open_checkpoint,
)
from app.evaluation.retrieval_aware_comparator import ScoredBackends
from app.rag.context_policies_v2 import DIVERSE, PRESERVE, context_signature, pack, saturated_persistence
from app.rag.evidence_context import ContextLimits
from app.rag.query_routed import Evidence, RetrievalBackends
from test_evidence_sufficiency import assessment_json, hit

GENERATION = ModelSettings("synthetic-generator", "fixture-v1", 0.0, 768, 17)
ASSESSMENT = ModelSettings("synthetic-assessor", "fixture-v1", 0.0, 384, 17)


class Fixtures:
    adapter_id = "synthetic-only"

    def __init__(self, assessment="sufficient"):
        self.calls = []
        self.assessment = assessment

    def send(self, prompt, settings, identity):
        self.calls.append((prompt, settings, identity))
        evidence = json.loads(prompt.rsplit("Evidence JSON array: ", 1)[1])
        first = evidence[0]["evidence_id"]
        if settings == ASSESSMENT:
            raw = assessment_json("sufficient", (first,), confidence=0.8) if self.assessment == "sufficient" else (
                assessment_json("insufficient", missing=("synthetic missing fact",)))
        else:
            raw = json.dumps({"status": "answered", "claims": [{"text": "Synthetic claims only.",
                                                                "evidence_ids": [first]}], "unresolved": []})
        return Reply(raw, 201, 39, "mock-" + str(len(self.calls)))


class PackerTests(unittest.TestCase):
    def test_preservation_proves_saturation_and_stays_exact(self):
        a, b, c = (hit(word, word, start=i * 10) for i, word in enumerate(("alpha", "beta", "gamma")))
        base = Evidence(Strategy.BM25, (a, b))
        limits = ContextLimits(max_items=2)
        first = pack(PRESERVE, [base], limits)
        second = pack(PRESERVE, [base, Evidence(Strategy.DENSE, (c,))], limits, first)
        self.assertTrue(saturated_persistence(PRESERVE, first, limits))
        self.assertFalse(saturated_persistence(DIVERSE, first, limits))
        self.assertEqual(context_signature(first), context_signature(second))

    def test_contained_overlap_drops_only_text_already_supplied(self):
        long = hit("alpha beta gamma", "long")
        contained = hit("beta", "contained", start=6)
        overlap = hit("gamma delta", "overlap", start=11)
        result = pack(DIVERSE, [Evidence(Strategy.DENSE, (long, contained, overlap))], ContextLimits())
        self.assertEqual([item.source.chunk_id for item in result.items], ["long", "overlap"])
        self.assertEqual(len(result.exclusions), 1)
        self.assertEqual(len(result.overlapping_pairs), 1)


class CheckpointTests(unittest.TestCase):
    def test_completed_receipt_reused_and_request_fingerprint_locked(self):
        transport = Mock(adapter_id="test", **{"send.return_value": Reply("valid", 8, 9, "mock-id")})
        with TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.sqlite3"
            with open_checkpoint(path, "study", Budget(1, 0, 1), "test") as ledger:
                _, original = ledger.call("job", "generation", 0, "prompt", "v2", GENERATION, transport)
                self.assertEqual(original["reported_input_tokens"], 8)
            with open_checkpoint(path, "study", Budget(1, 0, 1), "test") as ledger:
                _, cached = ledger.call("job", "generation", 0, "prompt", "v2", GENERATION, transport)
                self.assertTrue(cached["reused"])
                self.assertEqual(cached["provider_calls_this_run"], 0)
                with self.assertRaisesRegex(CheckpointBlocked, "fingerprint"):
                    ledger.call("job", "generation", 0, "changed", "v2", GENERATION, transport)
                with self.assertRaisesRegex(CheckpointBlocked, "budget"):
                    ledger.call("new-job", "generation", 0, "prompt", "v2", GENERATION, transport)
        transport.send.assert_called_once()

    def test_explicit_retry_for_not_sent_only_unknown_and_interruption_stay_blocked(self):
        transport = Mock(adapter_id="test", **{"send.side_effect": [
            DefinitelyNotSent(), Reply("synthetic"), TimeoutError(), KeyboardInterrupt()]})
        with TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.sqlite3"
            with open_checkpoint(path, "study", Budget(7, 7, 7), "test") as ledger:
                with self.assertRaisesRegex(CheckpointBlocked, "not_sent"):
                    ledger.call("safe", "generation", 0, "prompt", "v2", GENERATION, transport)
                slot = fingerprint(["safe", "generation", 0])
                ledger.allow_retry(slot, "Synthetic pre-dispatch fixture.")
                ledger.call("safe", "generation", 0, "prompt", "v2", GENERATION, transport)
                with self.assertRaisesRegex(CheckpointBlocked, "uncertain"):
                    ledger.call("uncertain", "generation", 0, "prompt", "v2", GENERATION, transport)
                with self.assertRaisesRegex(CheckpointBlocked, "certified"):
                    ledger.allow_retry(fingerprint(["uncertain", "generation", 0]), "Do not duplicate.")
                with self.assertRaises(KeyboardInterrupt):
                    ledger.call("pending", "generation", 0, "prompt", "v2", GENERATION, transport)
            with open_checkpoint(path, "study", Budget(7, 7, 7), "test") as ledger:
                with self.assertRaisesRegex(CheckpointBlocked, "pending"):
                    ledger.call("pending", "generation", 0, "prompt", "v2", GENERATION, transport)
                self.assertEqual(ledger.accounting()["unknown_dispatch_attempts"], 2)
                self.assertEqual(ledger.accounting()["confirmed_provider_calls"], 1)
        self.assertEqual(transport.send.call_count, 4)


class IntegrationTests(unittest.TestCase):
    def setup_runner(self, directory, transport):
        docs = {f"d{i}": hit(f"synthetic dense passage {i}", f"d{i}", start=i * 100).document for i in range(20)}
        docs.update({f"b{i}": hit(f"synthetic lexical passage {i}", f"b{i}", start=i * 100).document
                     for i in range(20)})
        dense = lambda query, k: [docs[f"d{i}"] for i in range(k)]
        bm25 = lambda query, k: [{"document": docs[f"b{i}"], "score": 2.0} for i in range(k)]
        fuse = lambda dense, lexical, k: [{"document": doc, "score": 0.1} for doc in dense[:k]]
        backends = RetrievalBackends(dense, bm25, fuse, 10, 10)
        original = Mock()
        original.run.return_value = {"strategy": "bm25", "ranked_chunk_ids": [f"b{i}" for i in range(5)],
                                     "dense_calls": 1, "bm25_calls": 1, "operations": [],
                                     "timings_ns": {"retrieval_ns": 0, "router_inference_ns": 0,
                                                    "feature_extraction_ns": 0}}
        question = Question("q1", "version1", "validation", "What synthetic evidence is present?")
        ledger = open_checkpoint(Path(directory) / "ledger.sqlite3", "fixture", Budget(90, 40, 50), transport.adapter_id)
        checkpoint = ledger.__enter__()
        self.addCleanup(ledger.__exit__, None, None, None)
        runner = PreparedRunner({"q1": question}, RunConfig(GENERATION, ASSESSMENT), checkpoint, transport,
                                FixedRouter(Strategy.BM25), backends, original, docs,
                                {"corpus": "c", "index": "i", "ridge": "r", "original": "o"})
        return question, runner

    def test_all_eight_systems_share_generation_settings_and_resume_without_calls(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        transport = Fixtures()
        question, runner = self.setup_runner(tmp.name, transport)
        rows = [runner.run(question, system) for system in SYSTEMS]
        self.assertEqual(len(rows), 8)
        self.assertEqual([row["response"]["status"] for row in rows], ["answered"] * 8)
        self.assertEqual(len(transport.calls), 11)
        self.assertEqual(rows[0]["backend_calls"], {"dense": 1, "bm25": 0})
        self.assertEqual(rows[3]["backend_calls"], {"dense": 1, "bm25": 1})
        self.assertEqual(rows[-1]["provider_requests"][-1]["reported_output_tokens"], 39)
        before = len(transport.calls)
        self.assertTrue(runner.run(question, "fixed_dense")["job_checkpoint_reused"])
        self.assertEqual(len(transport.calls), before)
        with self.assertRaisesRegex(ValueError, "authorized"):
            runner.run(Question("q1", "version1", "test", question.query), "fixed_dense")

    def test_strict_mode_abstains_after_two_escalations_with_no_generation(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        transport = Fixtures("insufficient")
        question, runner = self.setup_runner(tmp.name, transport)
        result = runner.run(question, "query_only_strict_abstention")
        self.assertEqual(result["response"]["status"], "abstained")
        self.assertEqual([row["cutoff"] for row in result["plans"]], [5, 10, 20])
        self.assertEqual(result["backend_calls"], {"dense": 2, "bm25": 2})
        self.assertEqual(result["retrieval_stop"], "identical_supplied_payload")
        self.assertEqual(len(transport.calls), 2)
        self.assertTrue(all(settings == ASSESSMENT for _, settings, _ in transport.calls))

    def test_versions_and_evidence_bind_semantic_metrics_independently_of_ids(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        question, runner = self.setup_runner(tmp.name, Fixtures())
        result = runner.run(question, "fixed_dense")
        self.assertEqual(score_answer(result)["deterministic"]["citation_validity"], 1.0)
        self.assertIsNone(score_answer(result)["semantic"])
        judgment = Judgment(result["answer_judgment_key"], question.version, result["supplied_payload_sha256"],
                            "synthetic_fixture", "fixture", ("f1", "f2"), ("f1",), ("unsupported",), False, True)
        scored = score_answer(result, judgment)
        self.assertEqual(scored["semantic"]["citation_entailment"], 0)
        self.assertEqual(scored["semantic"]["reference_completeness"], 0.5)
        self.assertEqual(population_semantics([scored], mode="synthetic_fixture",
                                              judge_id="fixture")["selective_answer_accuracy"], 0)
        self.assertIsNone(population_semantics([scored], mode="human", judge_id="fixture")["selective_answer_accuracy"])
        self.assertEqual(citation_probe('{"status":"answered","claims":[{"evidence_ids":["invented"]}],'
                                        '"unresolved":[]}', set())["valid"], 0)

    def test_batch_registry_excludes_explicitly_injected_heldout_ids(self):
        inputs = SimpleNamespace(phases={"train-id": "train"}, entries={
            "train-id": {"question_version": "v", "record": {"question": "Synthetic question?"}}})
        authorized = prepare_registry(inputs, {"question_ids": {"train": ["train-id"], "validation": []}})
        self.assertEqual(authorized["train-id"].partition, "train")
        with self.assertRaisesRegex(ValueError, "held out"):
            prepare_registry(inputs, {"question_ids": {"test": ["heldout"]}})

    def test_original_backend_failure_preserves_attempt_accounting(self):
        scored = Mock(side_effect=RuntimeError())
        backends = ScoredBackends(scored, Mock(), Mock(), Mock())
        with self.assertRaises(OriginalExecutionFailure) as captured:
            ObservableOriginal(backends, Mock()).run("Synthetic fixture?")
        self.assertEqual(len(captured.exception.operations), 1)
        self.assertEqual(captured.exception.operations[0]["component"], "dense")
        self.assertFalse(captured.exception.operations[0]["success"])
