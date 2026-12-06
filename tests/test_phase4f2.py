"""Regression tests for generation-free traces, attribution and versioned review."""

import csv
from dataclasses import asdict
from hashlib import sha256
from io import StringIO
import unittest
from unittest.mock import Mock

from app.adaptive.query_routing import FixedRouter, Strategy
from app.benchmark_data.identifiers import fingerprint
from app.evaluation.escalation_study_metrics import new_attribution, offline_oracle, span_cover
from app.evaluation.escalation_study_runtime import BackendRecorder, BlockedGenerator, RetrievalOnlyPipeline, StudyLadder
from app.evaluation.phase4f2_review import (
    BINDING, CONTEXT_SCHEMA, HEADER, BoundContext, assess_workload, human_metrics, parse_judgments, rebuild_context,
)
from app.rag.adaptive_pipeline import PipelineConfig
from app.rag.evidence_context import ContextLimits, build_context
from app.rag.query_routed import Evidence, QueryRoutedRetrieval, RetrievalBackends
from app.rag.sufficiency import (
    AlwaysInsufficient, AlwaysSufficient, AssessmentState, ClassifierAssessor, LLMAssessor, LexicalHeuristic,
)
from test_evidence_sufficiency import assessment_json, hit, mocked_provider


class StudyRuntimeTests(unittest.TestCase):
    def execute(self, strategy, lexical=False):
        dense_docs = [hit(f"alpha benchmark passage dense {i}", f"d{i}", start=i * 100).document for i in range(20)]
        bm25_docs = [hit(f"alpha benchmark passage bm25 {i}", f"b{i}", start=i * 100).document for i in range(20)]
        dense = Mock(side_effect=lambda query, k: dense_docs[:k])
        bm25 = Mock(side_effect=lambda query, k: [{"document": doc, "score": 1.0} for doc in bm25_docs[:k]])
        fuse = Mock(side_effect=lambda dense, lexical, k: [{"document": doc, "score": 0.1}
                                                           for doc in dense[:k]])
        recorder = BackendRecorder(RetrievalBackends(dense, bm25, fuse, 10, 10))
        generator = BlockedGenerator()
        controller = RetrievalOnlyPipeline(QueryRoutedRetrieval(FixedRouter(strategy), recorder.backends()),
                                           LexicalHeuristic() if lexical else AlwaysInsufficient(),
                                           StudyLadder(lexical_gate=lexical), generator, PipelineConfig())
        return controller.run_observed("alpha benchmark", recorder), dense, bm25, fuse

    def test_independent_depth_and_cached_hybrid_fusion_no_generation(self):
        row, dense, bm25, fuse = self.execute(Strategy.HYBRID)
        self.assertEqual([entry["plan"]["cutoff"] for entry in row["rounds"]], [5, 10, 20])
        self.assertEqual([entry.kwargs["k"] for entry in dense.call_args_list], [10, 20])
        self.assertEqual([entry.kwargs["k"] for entry in bm25.call_args_list], [10, 20])
        self.assertEqual([entry.kwargs["k"] for entry in fuse.call_args_list], [5, 10, 20])
        self.assertEqual(row["rounds"][1]["cache_hits"], 2)
        self.assertEqual(row["trace"]["generation_calls"], 0)

    def test_lexical_uncertainty_allows_only_one_complementary_round(self):
        row, dense, bm25, fuse = self.execute(Strategy.BM25, True)
        self.assertEqual([entry["plan"]["strategy"] for entry in row["rounds"]], ["bm25", "dense"])
        self.assertEqual([entry["plan"]["cutoff"] for entry in row["rounds"]], [5, 10])
        dense.assert_called_once_with("alpha benchmark", k=10)
        bm25.assert_called_once_with("alpha benchmark", k=5)
        fuse.assert_not_called()
        self.assertEqual(row["trace"]["assessments"][-1]["state"], "uncertain")
        self.assertEqual(row["trace"]["retrieval_stop_reason"], "policy_stopped")


class OfflineScoringTests(unittest.TestCase):
    def test_hybrid_candidate_attribution_and_partial_coverage(self):
        gold = [[{"start": 0, "end": 10, "document_id": "s", "page_number": 1}]]
        a = {"chunk_id": "a", "document_id": "s", "page_number": 1, "start": 0, "end": 4, "retrieval_round": 0}
        b = {"chunk_id": "b", "document_id": "s", "page_number": 1, "start": 4, "end": 10, "retrieval_round": 1}
        rounds = [{"plan": {"strategy": "bm25"}, "backend_candidate_ids": {"bm25": ["a"]}},
                  {"plan": {"strategy": "hybrid"}, "backend_candidate_ids": {"dense": ["b"], "bm25": ["a"]}}]
        self.assertEqual(span_cover(gold, [a])["fraction"], 0.4)
        self.assertEqual(span_cover(gold, [a, b])["complete"], 1)
        result = new_attribution(gold, [a, b], [a], {"a"}, rounds)
        self.assertEqual((result["new_dense_exclusive"], result["new_hybrid_output"]), (1, 1))
        self.assertEqual(result["new_bm25_candidates"], 0)

    def test_oracle_prefers_cheapest_covering_prefix_with_no_live_timing(self):
        row = {"coverage_eligible": True, "rounds": [
            {"supplied_coverage": {"complete": 0, "fraction": 0.2}, "cumulative_calls": 1},
            {"supplied_coverage": {"complete": 1, "fraction": 1}, "cumulative_calls": 2},
            {"supplied_coverage": {"complete": 1, "fraction": 1}, "cumulative_calls": 4},
        ], "timings_ns": {"total_ns": 300}}
        oracle = offline_oracle(row)
        self.assertEqual(oracle["oracle_prefix"], 1)
        self.assertEqual(len(oracle["rounds"]), 2)
        self.assertIsNone(oracle["timings_ns"])
        self.assertEqual(len(row["rounds"]), 3)


class ReviewTests(unittest.TestCase):
    def setUp(self):
        h = hit("alpha evidence answers the question", "x")
        self.documents = {"x": h.document}
        ctx = build_context((Evidence(Strategy.BM25, (h,)),), ContextLimits())
        self.packet = {"context_id": fingerprint([CONTEXT_SCHEMA, "q", "v", ctx.supplied_ids]),
                       "context_schema": CONTEXT_SCHEMA, "question_id": "q", "question_version": "v",
                       "query": "alpha question", "supplied_ids": list(ctx.supplied_ids),
                       "representative_payload_sha256": sha256(ctx.payload.encode()).hexdigest(),
                       "passages": [{"evidence_id": e.evidence_id, "source": asdict(e.source), "text": e.text}
                                    for e in ctx.items]}
        self.unit = BoundContext(self.packet, ctx, "train")
        self.archive = {**self.packet, "representative_payload": ctx.payload}
        self.obs = {"job": {"question_id": "q", "question_version": "v", "strategy": "bm25"},
                    "ranked": [{"chunk_id": "x", "score": h.score}]}
        self.units = {self.packet["context_id"]: self.unit}

    def csv_record(self, **fields):
        spool = StringIO(newline="")
        writer = csv.DictWriter(spool, fieldnames=HEADER)
        writer.writeheader()
        writer.writerow({**{key: self.packet[key] for key in BINDING}, **fields})
        return spool.getvalue().encode()

    def test_rebuilds_exact_context_and_rejects_altered_source_or_version(self):
        self.assertEqual(rebuild_context(self.packet, self.archive, self.obs, self.documents), self.unit.context)
        with self.assertRaisesRegex(ValueError, "payload"):
            rebuild_context({**self.packet, "representative_payload_sha256": "changed"},
                            self.archive, self.obs, self.documents)
        with self.assertRaisesRegex(ValueError, "version"):
            parse_judgments(self.csv_record(question_version="changed"), self.units)

    def test_mocked_llm_and_classifier_workload_keep_human_labels_separate(self):
        provider = mocked_provider()
        provider.generate.return_value = assessment_json("sufficient", self.unit.context.supplied_ids)
        model = Mock(spec=["predict"])
        model.predict.return_value = ["uncertain"]
        predictions = assess_workload(self.units, {"positive": AlwaysSufficient(),
                                                   "llm_mock": LLMAssessor(provider),
                                                   "classifier_mock": ClassifierAssessor(model, "synthetic")})
        self.assertEqual([row["assessment"]["state"] for row in predictions],
                         [AssessmentState.SUFFICIENT, AssessmentState.SUFFICIENT, AssessmentState.UNCERTAIN])
        self.assertEqual(parse_judgments(self.csv_record(), self.units), [])
        self.assertEqual(human_metrics(predictions, [])["reviewer_summaries"], [])
        supplied, = self.unit.context.supplied_ids
        synthetic = {"reviewer_id": "synthetic-test", "reviewed_at": "2026-12-06T10:30:00+05:30",
                     "duration_minutes": 2, "sufficiency": "sufficient", "supporting_ids": supplied,
                     "rationale": "Synthetic parser fixture only."}
        judged = parse_judgments(self.csv_record(**synthetic), self.units)
        self.assertEqual(human_metrics(predictions, judged)["semantic_judgment_count"], 1)
        with self.assertRaisesRegex(ValueError, "evidence"):
            parse_judgments(self.csv_record(**{**synthetic, "supporting_ids": "unknown"}), self.units)
