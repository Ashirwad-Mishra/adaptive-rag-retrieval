"""Synthetic tests for draft evidence, eligibility and review exports."""

import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.benchmark_data.identifiers import file_sha256, fingerprint, make_page
from app.benchmark_data.pilot import (
    REVIEW_FIELDS, build_pilot, create_candidate, eligible_groups, leakage_report,
    locate_evidence, review_csv, review_html, truncation_status, verify_pilot,
)
from app.benchmark_data.processing import INDEX_VERSION
from app.benchmark_data.schema import ChunkRecord, CorpusManifest, DocumentRecord, Preprocessing
from app.benchmark_data.validation import validate_questions


def fixture_document(key: str) -> DocumentRecord:
    return DocumentRecord(
        key, "Title & scope", None, None, None, None, None, None, None,
        f"{key}.pdf", "0" * 64, 1, 2, None, 2, "ok", 2, None,
    )


def mock_offsets(_chunk, _text, _item) -> dict:
    return {"chunk_tokens_with_special_tokens": 40, "token_limit": 256,
            "chunk_exceeds_limit": False, "evidence_token_status": "fully_retained"}


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.pages = [
            make_page("sample", 1, "The algorithm uses hyper-\nparameters."),
            make_page("sample", 2, "An independent result improves accuracy."),
        ]
        self.chunks = [
            ChunkRecord(
                f"chunk-{page.page_number}", page.document_id, page.page_number,
                0, len(page.text), page.text_sha256, fingerprint({"fixture": True}),
            ) for page in self.pages
        ]
        self.documents = {"sample": fixture_document("sample")}
        config = Preprocessing("fixture", "1", "none", "fixture", 800, 150, {})
        self.manifest = CorpusManifest(1, "fixtures", config, list(self.documents.values()))
        self.spec = {
            "document_id": "sample", "page_number": 1,
            "opening": "The algorithm", "closing": "hyperparameters.",
            "relevance": "The method uses hyperparameters.",
        }

    def candidate(self, groups: list, **changes):
        draft = {
            "key": "01", "category": "conceptual", "difficulty": "medium",
            "question": "What type of settings does the algorithm use?",
            "reference_answer": "Hyperparameters.", "essential_facts": ["Hyperparameters."],
            "construction_rationale": "Read the method description.", "evidence_groups": groups,
            **changes,
        }
        text = {(page.document_id, page.page_number): page.text for page in self.pages}
        details = {
            k: {"warnings": [], "source_filename": "sample.pdf", "original_start": 4}
            for k in text
        }
        chunks = {(chunk.document_id, chunk.page_number): [chunk] for chunk in self.chunks}
        return create_candidate(draft, text, chunks, self.documents, {"sample": "fixture"},
                                details, mock_offsets, "2026-12-06T12:00:00+00:00")

    def test_quote_uses_exact_extracted_offsets(self):
        item, _ = locate_evidence(self.spec, self.pages[0].text, [self.chunks[0]])
        self.assertEqual(item.quote, self.pages[0].text[item.start:item.end])
        self.assertIn("hyper-\nparameters", item.quote)
        with self.assertRaisesRegex(ValueError, "identifiable"):
            locate_evidence({**self.spec, "closing": "unknown"}, self.pages[0].text,
                            [self.chunks[0]])

    def test_candidate_identity_is_stable_and_review_is_pending(self):
        row, metadata = self.candidate([[self.spec]])
        edited, _ = self.candidate([[self.spec]], question="What settings does it use?")
        self.assertEqual(row.question_id, edited.question_id)
        self.assertEqual(row.family_id, edited.family_id)
        self.assertIsNone(row.split)
        self.assertEqual(row.annotation_status, "draft")
        self.assertIsNone(row.review.reviewer_id)
        evidence = next(iter(metadata["evidence"].values()))
        self.assertEqual(evidence["original_page_start"], 4)

    def test_missing_reference_with_evidence_rejected(self):
        with self.assertRaisesRegex(ValueError, "answerability disagree"):
            self.candidate([[self.spec]], reference_answer=None, essential_facts=[])

    def test_joint_groups_and_alternatives_are_distinct(self):
        second = {**self.spec, "page_number": 2, "opening": "An independent",
                  "closing": "accuracy."}
        multi, extras = self.candidate([[self.spec, second]], category="multi_hop")
        self.assertEqual(multi.answerability, "multiple_passages")
        self.assertTrue(all(i["jointly_required"] for i in extras["evidence_groups"][0]["members"]))
        self.assertEqual(eligible_groups(multi, {"chunk-1"}), [])
        self.assertEqual(len(eligible_groups(multi, {"chunk-1", "chunk-2"})), 1)
        alternatives, _ = self.candidate([[self.spec], [second]])
        self.assertEqual(eligible_groups(alternatives, {"chunk-2"}),
                         [alternatives.gold_evidence_groups[1].group_id])
        same_span, _ = self.candidate([[self.spec, self.spec]], category="multi_hop")
        findings = validate_questions(
            [same_span], self.manifest, self.pages, self.chunks, "fixed_corpus",
            require_splits=False,
        )
        self.assertIn("distinct_evidence", {item.code for item in findings})

    def test_duplicate_and_evidence_links_reported_without_splits(self):
        row, _ = self.candidate([[self.spec]])
        duplicate, _ = self.candidate([[self.spec]], key="02")
        changes = leakage_report([row, duplicate], self.chunks)
        self.assertEqual(changes["exact_normalized_duplicate_count"], 1)
        self.assertEqual(len(changes["identical_quotation_pairs"]), 1)
        self.assertEqual(changes["protocols"]["fixed_corpus"]["component_sizes"], [2])
        self.assertFalse(changes["split_assignments_created"])

    def test_truncation_uses_token_offsets(self):
        full = [(0, 0), (0, 2), (3, 5), (6, 8)]
        retained = [(0, 0), (0, 2), (3, 5)]
        self.assertEqual(truncation_status(full, retained, 0, 5), "fully_retained")
        self.assertEqual(truncation_status(full, retained, 3, 8), "partially_truncated")
        self.assertEqual(truncation_status(full, retained, 6, 8), "beyond_truncation")

    def test_review_is_escaped_and_human_fields_are_blank(self):
        row, metadata = self.candidate([[self.spec]], question="What does <x> mean?")
        extras = {row.question_id: metadata}
        html = review_html([row], extras)
        self.assertIn("&lt;x&gt;", html)
        self.assertIn("../../source/pdfs/sample.pdf#page=1", html)
        self.assertNotIn("Title & scope", html)
        parsed = csv.DictReader(io.StringIO(review_csv([row], extras).decode("utf-8-sig")))
        fields = next(parsed)
        self.assertTrue(all(fields[field] == "" for field in REVIEW_FIELDS))

    def test_publication_leaves_frozen_inputs_untouched(self):
        row, metadata = self.candidate([[self.spec]])
        with tempfile.TemporaryDirectory() as folder:
            release = Path(folder) / "fixtures"
            paths = (
                "pilot/construction-intake-v1.json", "pilot/methodology-v1.md",
                "corpus.json", "SHA256SUMS.txt", "extracted/processing-manifest.json",
                "subsets/corpus-10.json", "subsets/corpus-25.json", "subsets/corpus-50.json",
                f"indexes/{INDEX_VERSION}/embedding-manifest.json",
                f"indexes/{INDEX_VERSION}/integrity-report.json",
                "historical/frozen.json",
            )
            originals = {}
            for path in paths:
                target = release / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("fixture", encoding="utf-8")
                originals[target] = file_sha256(target)

            analyzed = ([row], {row.question_id: metadata}, {}, [], {},
                        self.manifest, self.pages, self.chunks, {})
            prior = {"exact": [], "near": []}
            with (
                patch("app.benchmark_data.pilot.analyze_pilot", return_value=analyzed),
                patch("app.benchmark_data.pilot.check_prior_questions", return_value=prior),
                patch("app.benchmark_data.pilot.resource_report", return_value=({}, {}, {})),
            ):
                directory = build_pilot(release)
                with self.assertRaises(FileExistsError):
                    build_pilot(release)
            verify_pilot(directory)
            self.assertEqual(originals, {path: file_sha256(path) for path in originals})
