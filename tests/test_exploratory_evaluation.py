"""Regression tests for Phase 4D using synthetic versions, rankings and checkpoints."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from app.evaluation.context_review import review_contexts, sample_review
from app.evaluation.exploratory_data import POPULATIONS, bind, member, permitted_ids, select_population, split_proposal
from app.evaluation.exploratory_metrics import describe, metric_row, paired_difference, routing_supervision
from app.evaluation.local_retrieval import Job, RetrievalEngine, connect_checkpoint, validate_ranking
from app.evaluation.phase4d import common_subset
from test_annotation_workflow import candidate
from test_evidence_sufficiency import hit


def synthetic(qid, question, source):
    entry = candidate(qid)
    entry["question_version"] = "version-" + qid
    entry["record"]["question"] = question
    entry["record"]["family_id"] = "family-" + qid
    entry["record"]["source_document_ids"] = [source]
    entry["record"]["gold_evidence_groups"][0]["items"][0].update(document_id=source, chunk_id=qid, end=6)
    entry["facets"]["domain"] = source
    return entry


def selection(entries):
    return bind({"mode": "exploratory", "members": [
        member(entry, "unreviewed_candidate_release", "test") for entry in entries.values()]})


def observation(rows, strategy="dense"):
    return {"job": vars(Job("ranking", 50, "q", "version-q", "train", strategy, "independent-top5")),
            "job_id": "synthetic-" + strategy, "ranked": rows, "requested_depth": 5,
            "timings_ns": {"retrieval_wall_ns": 1_000_000}, "calls": {"dense": 1, "bm25": 0},
            "empty_result": not rows, "error": None}


def result(chunk_id, *, start=0, end=6, document_id="s"):
    return {"chunk_id": chunk_id, "page_number": 1, "document_id": document_id, "start": start, "end": end, "score": 1}


class PopulationTests(unittest.TestCase):
    def test_tier_eligibility_and_manifest_binding(self):
        entry = synthetic("q", "What does quartz contain?", "s")
        registry = bind({"populations": {name: {"members": [member(entry, tier, "example")]}
                                          for name, tier in POPULATIONS.items()}})
        with self.assertRaisesRegex(ValueError, "validation tier"):
            select_population(registry, "ai-candidates-250", "confirmatory", "single_reviewer_validated")
        with self.assertRaisesRegex(ValueError, "validation tier"):
            select_population(registry, "single-reviewer", "confirmatory", "independently_validated")
        self.assertEqual(select_population(registry, "adjudicated", "confirmatory",
                                          "independently_validated")["mode"], "confirmatory")
        registry["populations"]["historical-100"]["members"][0]["question_version"] = "edited"
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            select_population(registry, "historical-100", "exploratory")

    def test_calibration_family_leakage_and_heldout_isolation(self):
        entries = {str(i): synthetic(str(i), phrase, f"source-{i}") for i, phrase in enumerate((
            "Quartz texture?", "Galena structure?", "Aluminum temperature?", "Expected reaction?",
            "Capillary effect?", "Polymer strength?", "Vapor pressure?", "Design goal?",
            "Optical method?", "Density model?"))}
        entries["1"]["record"]["family_id"] = entries["0"]["record"]["family_id"]
        entries["2"]["record"]["source_document_ids"] = entries["0"]["record"]["source_document_ids"]
        selected = selection(entries)
        fixed = split_proposal(entries, [], {"0"}, selected)
        self.assertEqual(fixed, split_proposal(entries, [], {"0"}, selected))
        self.assertEqual(fixed["calibration_linked_ids"], ["0", "1"])
        test_ids = fixed["splits"]["test"]["question_ids"]
        self.assertTrue(test_ids)
        self.assertFalse(set(test_ids) & permitted_ids(fixed, selected).keys())
        unseen = split_proposal(entries, [], {"0"}, selected, protocol="unseen_document")
        self.assertIn("2", unseen["calibration_linked_ids"])
        cross = split_proposal(entries, [], {"0"}, selected, protocol="cross_domain", heldout_domain="source-9")
        self.assertEqual(cross["splits"]["test"]["question_ids"], ["9"])
        tampered = deepcopy(fixed)
        del tampered["fingerprint"]
        tampered["splits"]["train"]["question_ids"].remove("1")
        tampered["splits"]["test"]["question_ids"].append("1")
        with self.assertRaisesRegex(ValueError, "leakage component"):
            permitted_ids(bind(tampered), selected)
        entries["0"]["question_version"] = "changed"
        with self.assertRaisesRegex(ValueError, "version or evidence"):
            split_proposal(entries, [], {"0"}, selected)

    def test_common_subset_requires_exact_annotated_membership(self):
        entries = {"q": synthetic("q", "Which mineral?", "s"), "x": synthetic("x", "Which alloy?", "other")}
        common = common_subset(entries, {"q": "train", "x": "validation"}, {"s"}, {"q"})
        self.assertEqual(common["question_ids"], ["q"])
        self.assertEqual(common["ineligible_counts"]["some_annotated_evidence_absent_from_smallest_corpus"], 1)


class CollectorTests(unittest.TestCase):
    def test_checkpoint_recovery_guards_and_duplicate_prevention(self):
        job = Job("ranking", 50, "q", "v1", "train", "dense", "independent-top5")
        held = Job("ranking", 50, "hidden", "v1", "test", "dense", "independent-top5")
        step = Mock(side_effect=[RuntimeError("interrupted"), {"ranked": []}])
        with TemporaryDirectory() as directory:
            log = Path(directory) / "checkpoint.sqlite3"
            with connect_checkpoint(log, "plan") as database:
                with self.assertRaisesRegex(RuntimeError, "interrupted"):
                    database.collect(job, step)
                self.assertEqual(database.count(), 0)
            with connect_checkpoint(log, "plan") as database:
                with self.assertRaisesRegex(ValueError, "Held-out"):
                    database.collect(held, step)
                output, reused = database.collect(job, step)
                self.assertFalse(reused)
            with connect_checkpoint(log, "plan") as database:
                self.assertEqual(database.collect(job, step), (output, True))
                self.assertEqual(database.count(), 1)
            with self.assertRaisesRegex(ValueError, "different execution plan"), connect_checkpoint(log, "other"):
                self.fail("Wrong plan was accepted")
        self.assertEqual(step.call_count, 2)

    def test_live_calls_and_timing_accounting_are_disjoint(self):
        a = hit("alpha", "a").document
        b = hit("beta", "b").document
        bm25 = Mock(documents=[a, b])
        bm25.retrieve.return_value = [{"document": b, "score": 1.0}, {"document": a, "score": 0.0}]
        dense = Mock()
        dense.count.return_value = 2
        dense.get.return_value = {"ids": ["a", "b"]}
        dense.query.return_value = {"ids": [["a", "b"]], "distances": [[0.5, 1.0]]}
        embedded = Mock()
        embedded.embed_query.return_value = [0.25] * 384
        engine = RetrievalEngine(dense, bm25, embedded, {"chunk_count": 2, "corpus_fingerprint": "test"}, "index")
        job = Job("ranking", 50, "q", "version-q", "train", "hybrid", "independent-top5")
        row = engine.execute(job, "Synthetic query")
        self.assertIsNone(row["error"])
        self.assertEqual(row["calls"], {"embedding": 1, "dense": 1, "bm25": 1, "fusion": 1})
        self.assertEqual(row["hybrid_candidate_depths"], {"dense": 10, "bm25": 10})
        timings = row["timings_ns"].copy()
        self.assertGreaterEqual(timings.pop("retrieval_wall_ns"), sum(timings.values()))
        with self.assertRaises(ValueError):
            validate_ranking([("unknown", 1)], engine.identifiers, 5, ascending=False)
        with self.assertRaises(ValueError):
            validate_ranking([("a", 1), ("b", 0)], engine.identifiers, 5, ascending=True)


class AnalysisTests(unittest.TestCase):
    def test_alternatives_partial_span_unknown_and_missing_corpus(self):
        entry = synthetic("q", "Which material?", "s")
        groups = entry["record"]["gold_evidence_groups"]
        first = groups[0]["items"][0]
        groups[0]["items"].append({**first, "chunk_id": "b", "start": 6, "end": 12})
        groups.append({"items": [{**first, "document_id": "alternate", "chunk_id": "c"}]})
        members = {"q", "b", "c", "unknown"}
        row = metric_row(observation([result("unknown", end=3)]), entry, members)["metrics"]["5"]
        self.assertEqual(row["chunk"]["unjudged_retrieved"], 1)
        self.assertEqual(row["span_group_fraction"], 0.25)
        self.assertEqual(row["span_complete_group"], 0)
        found = metric_row(observation([result("c", document_id="alternate")]), entry, members)["metrics"]["5"]
        self.assertEqual(found["span_complete_group"], 1)
        missing = metric_row(observation([]), entry, {"q"})
        self.assertEqual(missing["evaluation_status"], "annotated_evidence_missing_from_corpus")
        entry["facets"]["answerability_detail"] = "partial_answerability"
        self.assertEqual(metric_row(observation([]), entry, members)["evaluation_status"], "descriptive_only")

    def test_routing_ties_and_all_strategy_misses(self):
        entry = synthetic("q", "Which material?", "s")
        methods = ("dense", "bm25", "hybrid")
        miss = {name: metric_row(observation([], name), entry, {"q"}) for name in methods}
        summary = routing_supervision(entry, miss)
        self.assertTrue(summary["all_strategy_miss"])
        self.assertIsNone(summary["objectives"]["reciprocal_rank"]["label"])
        self.assertIsNone(summary["utility_regret"]["dense"])
        ranks = {name: metric_row(observation([result("q")] if name != "hybrid" else [], name), entry, {"q"})
                 for name in methods}
        scored = routing_supervision(entry, ranks)
        self.assertEqual(scored["objectives"]["reciprocal_rank"]["preferred_strategies"], ["dense", "bm25"])
        self.assertEqual(len(scored["features"]), 23)
        self.assertGreater(scored["utility_regret"]["hybrid"], 0)

    def test_pairing_sampling_and_latency_statistics(self):
        left, right, groups = {"q": 1, "x": 0, "y": 1}, {"q": 0, "x": 1, "y": 1}, {"q": 0, "x": 0, "y": 1}
        stats = paired_difference(left, right, groups, min_groups=2, resamples=20)
        self.assertEqual((stats["wins"], stats["ties"], stats["losses"]), (1, 1, 1))
        self.assertEqual(stats["groups"], 2)
        self.assertEqual(stats["bootstrap_95_ci"], [0., 0.])
        self.assertIsNone(paired_difference(left, right, groups)["bootstrap_95_ci"])
        self.assertEqual(describe([1, 2, 5])["median"], 2)
        self.assertEqual(describe([3])["p95"], 3)

    def test_review_deduplication_and_inclusion_probabilities(self):
        entry = synthetic("q", "Which material?", "s")
        doc = hit("alpha beta", "q", source="s").document
        ranked = [result("q")]
        observations = [observation(ranked, "dense"), observation(ranked, "bm25")]
        metrics = {("q", name): metric_row(row, entry, {"q"})
                   for name, row in zip(("dense", "bm25"), observations, strict=True)}
        pool = review_contexts(observations, {"q": entry}, {"q": doc}, metrics)
        self.assertEqual(len(pool), 1)
        self.assertEqual(len(pool[0]["variants"]), 2)
        sampled, provenance = sample_review(pool, representative_n=1)
        self.assertEqual(sampled[0]["inclusion_probability"], 1)
        self.assertEqual(provenance["judgments_populated"], 0)
        with self.assertRaisesRegex(ValueError, "deduplicated"):
            sample_review(pool + pool)
