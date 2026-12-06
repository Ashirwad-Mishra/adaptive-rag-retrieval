"""Synthetic checkpoint and duplicate validation tests for the expansion."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.expansion import (
    Sources, check_duplicate_rows, check_seal, keys_through, load_completed,
    progress, publish_checkpoint, score_counts,
)
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import ChunkRecord, Provenance, QuestionRecord, Review


class CheckpointTests(unittest.TestCase):
    def setup_checkpoint(self, root: Path) -> dict:
        intake = root / "intake/batch-01.json"
        atomic_json(intake, {"schema_version": 1})
        return {
            "batch": 1, "status": "validated",
            "intake_sha256": file_sha256(intake),
            "items": [{"details": {"intake_key": key}} for key in keys_through(10)],
            "completed_keys": keys_through(10), "remaining_keys": keys_through(100)[10:],
            "cumulative_statistics": {"total": 60},
        }

    def test_interrupt_before_publication_then_resume(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            checkpoint = self.setup_checkpoint(root)
            parent = root / "checkpoints"
            parent.mkdir()
            interrupted = parent / ".staging-simulated"
            interrupted.mkdir()
            (interrupted / "checkpoint.json").write_text("{broken", encoding="utf-8")
            self.assertEqual(load_completed(root), [])
            self.assertEqual(progress(root, [])["completed_count"], 0)
            publish_checkpoint(root, checkpoint)
            completed = load_completed(root)
            stats = progress(root, completed)
            self.assertEqual(stats["completed_count"], 10)
            self.assertEqual(stats["remaining_keys"][0], "A011")
            self.assertEqual(stats["latest_cumulative_statistics"]["total"], 60)
            self.assertIn(interrupted.name, stats["unfinished_stage_directories"])

    def test_atomic_write_failure_is_unpublished(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            checkpoint = self.setup_checkpoint(root)
            with patch("app.benchmark_data.expansion.seal", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    publish_checkpoint(root, checkpoint)
            self.assertEqual(load_completed(root), [])
            publish_checkpoint(root, checkpoint)
            self.assertEqual(len(load_completed(root)), 1)

    def test_checkpoint_is_not_replaced_and_prior_file_is_unchanged(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            prior = root / "pilot-v2.json"
            prior.write_bytes(b"immutable earlier release")
            expected = file_sha256(prior)
            checkpoint = self.setup_checkpoint(root)
            publish_checkpoint(root, checkpoint)
            stage = root / "checkpoints/batch-01"
            checksum = check_seal(stage)
            with self.assertRaises(FileExistsError):
                publish_checkpoint(root, checkpoint)
            self.assertEqual(checksum, check_seal(stage))
            self.assertEqual(expected, file_sha256(prior))
            atomic_json(root / "intake/batch-01.json", {"changed": True})
            with self.assertRaisesRegex(ValueError, "inputs or completion"):
                load_completed(root)

    def test_a_gap_is_an_integrity_error(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            checkpoint = self.setup_checkpoint(root)
            publish_checkpoint(root, {**checkpoint, "batch": 2})
            with self.assertRaisesRegex(ValueError, "gap"):
                load_completed(root)


class CollectionTests(unittest.TestCase):
    def test_evidence_must_match_the_selected_chunk(self):
        evidence = {
            "document_id": "paper", "page_number": 1, "chunk_start": 0,
            "opening": "Unsupported text", "closing": "quotation.",
        }
        fixture = Sources.__new__(Sources)
        fixture.by_page = {("paper", 1): [ChunkRecord("chunk", "paper", 1, 0, 20, "h", "p")]}
        fixture.page_text = {("paper", 1): "Actual source text."}
        with self.assertRaisesRegex(ValueError, "identifiable indexed span"):
            fixture.author({"key": "A001", "evidence_groups": [[evidence]]})

    def mock_question(self, key: str, text: str) -> QuestionRecord:
        return QuestionRecord(
            key, text, "factual", "easy", f"family-{key}", None, "unanswerable", [], [],
            Provenance("llm_assisted", "fixture", "candidate", "fixture",
                       "2026-12-06T15:00:00+00:00"),
            "draft", Review("pending", None, None, None), None,
        )

    def test_normalized_reuse_of_prior_question_fails(self):
        original = self.mock_question("original", "Which timer is used?")
        duplicate = self.mock_question("new", "Which timer is used!")
        with self.assertRaisesRegex(ValueError, "question reuse"):
            check_duplicate_rows([duplicate], [original])

    def test_cumulative_eligibility_excludes_partial_case(self):
        record = {"category": "factual", "difficulty": "easy", "answerability": "single_passage"}
        meta = {
            "difficulty_axes": {"retrieval": 1, "reasoning": 1, "evidence": 1},
            "query_characteristics": ["numerical_need"],
            "answerability_detail": "fully_answerable", "evidence_scope": "single_passage",
            "reasoning_type": "single_passage", "dependent": False,
        }
        answerable = {
            "record": record, "details": {"domain": "example"}, "metadata": meta,
            "eligibility": {"10": [], "25": ["g1"], "50": ["g1"]},
        }
        partial = {
            **answerable, "record": {**record, "answerability": "unanswerable"},
            "metadata": {**meta, "answerability_detail": "partial_answerability"},
            "eligibility": {"10": [], "25": [], "50": []},
        }
        report = score_counts([answerable, partial])
        self.assertEqual(report["total"], 2)
        self.assertEqual(report["eligible"], {"10": 0, "25": 1, "50": 1})
        self.assertEqual(report["answerability"], {"fully_answerable": 1, "partial_answer": 1})
