"""Synthetic tests for the independent benchmark data infrastructure."""

import io
import json
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from dataclasses import asdict, replace
from pathlib import Path

from app.benchmark_data.__main__ import check_directory
from app.benchmark_data.corpus import inspect_pdf, validate_corpus
from app.benchmark_data.identifiers import (
    context_id, document_id, file_sha256, make_chunk, make_page, question_id,
    text_sha256,
)
from app.benchmark_data.schema import (
    CorpusManifest, DocumentRecord, EvidenceCoverage, EvidenceGroup, EvidenceItem,
    Preprocessing, Provenance, QuestionRecord, RankedChunk, Review,
    SufficiencyRecord, decode, relevant_chunk_ids, relevant_document_ids,
    relevant_pages,
)
from app.benchmark_data.splitting import connected_questions, plan_split
from app.benchmark_data.validation import validate_questions, validate_sufficiency

DATE = "2026-01-01T00:00:00+00:00"
PROVENANCE = Provenance("human", "fixture-annotator", "researcher", "fixture", DATE)
REVIEW = Review("approved", "fixture-reviewer", "human", DATE)
VERSION = "synthetic-v1"


def doc(name: str) -> DocumentRecord:
    digest = text_sha256(name)
    return DocumentRecord(
        document_id=document_id(digest), title="Synthetic title",
        authors=["Fixture author"], publication_year=2025, doi=None,
        source_identifier=f"fixture:{name}",
        source_url="https://example.invalid/synthetic", acquired_on="2026-01-01",
        license_or_access="Synthetic fixture", local_filename=name + ".pdf",
        sha256=digest,
        file_bytes=len(name), page_count=1, text_statistics=None,
        usable_page_count=1, extraction_status="ok", chunk_count=None,
        exclusion_reason=None,
    )


class BenchmarkFixtures(unittest.TestCase):
    def setUp(self):
        self.config = Preprocessing("fake", "1", "none", "span", 20, 4, {})
        self.a, self.b, self.c = [doc(name) for name in ("a", "b", "c")]
        self.corpus = CorpusManifest(1, VERSION, self.config, [self.a, self.b, self.c])
        self.page_a = make_page(
            self.a.document_id, 1,
            "Alpha evidence. Beta evidence. Alpha evidence. Other evidence.",
        )
        self.page_b = make_page(self.b.document_id, 1, "Delta evidence.")
        self.page_c = make_page(self.c.document_id, 1, "Gamma evidence.")
        self.pages = [self.page_a, self.page_b, self.page_c]
        self.first = make_chunk(self.page_a, 0, 15, self.config)
        self.overlap = make_chunk(self.page_a, 10, 25, self.config)
        self.second = make_chunk(self.page_a, 16, 30, self.config)
        self.repeated = make_chunk(self.page_a, 31, 46, self.config)
        self.unique = make_chunk(self.page_a, 47, 62, self.config)
        self.foreign = make_chunk(self.page_b, 0, 15, self.config)
        self.third = make_chunk(self.page_c, 0, 15, self.config)
        self.chunks = [self.first, self.overlap, self.second, self.repeated,
                       self.unique, self.foreign, self.third]

    def evidence(self, chunk, key):
        page = next(p for p in self.pages if p.document_id == chunk.document_id)
        return EvidenceItem(key, chunk.document_id, chunk.page_number, chunk.chunk_id,
                            chunk.start, chunk.end, page.text[chunk.start:chunk.end])

    def question(self, key, chunk=None, **changes):
        chunk = chunk or self.first
        row = QuestionRecord(
            question_id(VERSION, key), f"Synthetic {key}?", "factual", "easy",
            f"family-{key}", "Fixture answer", "single_passage",
            [EvidenceGroup("gold", [self.evidence(chunk, "e1")])],
            [chunk.document_id], PROVENANCE, "validated", REVIEW, None,
        )
        return replace(row, **changes)

    def findings(self, questions, protocol="fixed_corpus", require_splits=False):
        return validate_questions(questions, self.corpus, self.pages, self.chunks,
                                  protocol, require_splits=require_splits)

    @staticmethod
    def codes(findings):
        return {finding.code for finding in findings}


class CorpusTests(BenchmarkFixtures):
    def test_manifest_decodes_and_accepts_versioned_chunks(self):
        self.assertEqual(decode(asdict(self.corpus), CorpusManifest), self.corpus)
        self.assertEqual(validate_corpus(self.corpus, self.pages, self.chunks), [])
        malformed = asdict(self.corpus)
        del malformed["documents"][0]["acquired_on"]
        with self.assertRaisesRegex(ValueError, r"documents\[0\].*acquired_on"):
            decode(malformed, CorpusManifest)

    def test_duplicate_hash_and_normalized_doi_are_reported(self):
        first = replace(self.a, doi="https://doi.org/10.5555/FIXTURE")
        duplicate = replace(first, local_filename="rename.pdf")
        alternate = replace(self.b, doi="doi:10.5555/fixture")
        manifest = replace(self.corpus, documents=[first, duplicate, alternate])
        findings = validate_corpus(manifest)
        duplicates = [item.record for item in findings if item.code == "duplicate_document"]
        self.assertIn("sha256", duplicates)
        self.assertIn("doi", duplicates)

    def test_unknown_metadata_and_unexpected_hash_are_separate(self):
        record = replace(self.a, source_url=None)
        manifest = replace(self.corpus, documents=[record])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / record.local_filename
            source.write_bytes(b"b")
            self.assertTrue({"missing_source_metadata", "unexpected_hash"}
                            <= self.codes(validate_corpus(manifest, source_dir=root)))
            self.assertEqual(source.read_bytes(), b"b")

    def test_document_id_ignores_filename_and_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            left, right = root / "a.pdf", root / "rename.pdf"
            for path in (left, right):
                path.write_bytes(b"synthetic PDF bytes")
            self.assertEqual(document_id(file_sha256(left)),
                             document_id(file_sha256(right)))

    def test_stable_chunk_ids_distinguish_locations_and_content(self):
        self.assertEqual(self.first.text_sha256, self.repeated.text_sha256)
        self.assertNotEqual(self.first.chunk_id, self.repeated.chunk_id)
        changed_page = make_page(self.a.document_id, 1, "New evidence..." + self.page_a.text)
        altered = make_chunk(changed_page, 0, 15, self.config)
        config = replace(self.config, chunk_overlap=6)
        new_config = make_chunk(self.page_a, 0, 15, config)
        self.assertNotEqual(altered.chunk_id, self.first.chunk_id)
        self.assertNotEqual(new_config.chunk_id, self.first.chunk_id)
        self.assertIn("chunk_identity_changed", self.codes(validate_corpus(
            replace(self.corpus, preprocessing=config), self.pages, self.chunks,
        )))

    def test_unrelated_document_and_order_do_not_affect_chunk_ids(self):
        before = make_chunk(self.page_a, 0, 15, self.config)
        changed = replace(self.corpus, documents=[doc("new"), self.c, self.b, self.a])
        after = make_chunk(self.page_a, 0, 15, changed.preprocessing)
        self.assertEqual(before, after)
        self.assertEqual(validate_corpus(changed, self.pages, self.chunks), [])

    def test_inspector_reports_valid_corrupt_and_empty_pdf_without_writes(self):
        import pymupdf

        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            good = folder / "good.pdf"
            with pymupdf.open() as pdf:
                page = pdf.new_page()
                page.insert_text((40, 40), "A synthetic sentence with plenty of readable text.")
                pdf.save(good)
            corrupt = folder / "corrupt.pdf"
            corrupt.write_bytes(b"invalid PDF bytes")
            empty = folder / "empty.pdf"
            empty.write_bytes(b"")
            before = {path.name: file_sha256(path) for path in folder.iterdir()}
            self.assertEqual(inspect_pdf(good).extraction_status, "ok")
            self.assertEqual(inspect_pdf(corrupt).extraction_status, "corrupt")
            self.assertEqual(inspect_pdf(empty).extraction_status, "empty")
            self.assertEqual(before, {path.name: file_sha256(path)
                                      for path in folder.iterdir()})


class QuestionTests(BenchmarkFixtures):
    def test_alternative_groups_and_relevance_projection(self):
        items = [self.evidence(self.first, "a"), self.evidence(self.foreign, "b")]
        alternative = [self.evidence(self.second, "c"), items[1]]
        row = self.question(
            "cross-paper", category="multi_hop", answerability="multiple_documents",
            gold_evidence_groups=[EvidenceGroup("set-a", items),
                                  EvidenceGroup("set-b", alternative)],
        )
        self.assertEqual(self.findings([row]), [])
        self.assertEqual(len(relevant_chunk_ids(row)), 3)
        self.assertEqual(set(relevant_pages(row)), {(self.a.document_id, 1),
                                                   (self.b.document_id, 1)})
        self.assertEqual(set(relevant_document_ids(row)),
                         {self.a.document_id, self.b.document_id})

    def test_missing_required_fields_gold_and_bad_quotations(self):
        row = self.question("item")
        payload = asdict(row)
        del payload["difficulty"]
        with self.assertRaisesRegex(ValueError, "difficulty"):
            decode(payload, QuestionRecord)
        missing = replace(row, gold_evidence_groups=[], reference_answer="")
        self.assertTrue({"missing_gold", "missing_reference_answer"}
                        <= self.codes(self.findings([missing])))
        bad = replace(self.evidence(self.first, "e"), quote="fabricated",
                      chunk_id=self.foreign.chunk_id)
        code = self.codes(self.findings([
            replace(row, gold_evidence_groups=[EvidenceGroup("g", [bad])])
        ]))
        self.assertTrue({"evidence_location", "quotation_mismatch"} <= code)

    def test_exact_duplicates_normalize_punctuation_case_and_space(self):
        first = self.question("one", question="  SYNTHETIC, text?")
        duplicate = self.question("two", question="synthetic text.")
        self.assertIn("exact_duplicate_question",
                      self.codes(self.findings([first, duplicate])))

    def test_multihop_must_use_distinct_nonoverlapping_evidence(self):
        row = self.question(
            "overlap", category="multi_hop", answerability="multiple_passages",
            gold_evidence_groups=[EvidenceGroup("g", [
                self.evidence(self.first, "e1"), self.evidence(self.overlap, "e2")
            ])],
        )
        self.assertIn("distinct_evidence", self.codes(self.findings([row])))

    def test_multihop_review_flags_when_one_chunk_contains_the_full_group(self):
        row = self.question(
            "covered-by-one", category="multi_hop", answerability="multiple_passages",
            gold_evidence_groups=[EvidenceGroup("g", [
                self.evidence(self.first, "e1"), self.evidence(self.second, "e2")
            ])],
        )
        self.assertEqual(self.findings([row]), [])
        long_chunk = make_chunk(self.page_a, 0, 30, self.config)
        code = self.codes(validate_questions(
            [row], self.corpus, self.pages, [*self.chunks, long_chunk], "fixed_corpus",
            require_splits=False,
        ))
        self.assertIn("one_chunk_covers_group", code)

    def test_unanswerable_is_valid_with_no_answer_or_gold(self):
        row = self.question("unanswerable", answerability="unanswerable",
                            reference_answer=None, gold_evidence_groups=[])
        self.assertEqual(self.findings([row]), [])
        self.assertEqual(relevant_chunk_ids(row), [])
        self.assertIn("unanswerable_gold", self.codes(self.findings([
            replace(row, reference_answer="made up")
        ])))

    def test_sufficiency_supports_both_verdicts_and_malformed_model_status(self):
        question = self.question("contexts")
        found = [RankedChunk(1, self.first.chunk_id)]
        absent = [RankedChunk(1, self.foreign.chunk_id)]
        sufficient = SufficiencyRecord(
            "correct", question.question_id, context_id(VERSION, question.question_id, found),
            found, "sufficient", [EvidenceCoverage("gold", ["e1"], [])],
            "Human reviewed the fictional evidence.", PROVENANCE, REVIEW, "malformed",
        )
        insufficient = replace(
            sufficient, annotation_id="missing", ranked_chunks=absent,
            context_id=context_id(VERSION, question.question_id, absent),
            label="insufficient", coverage=[EvidenceCoverage("gold", [], ["e1"])],
            model_verdict_status="not_run",
        )
        self.assertEqual(validate_sufficiency(
            [sufficient, insufficient], [question], self.chunks, VERSION,
        ), [])
        false = replace(insufficient, coverage=[EvidenceCoverage("gold", ["e1"], [])])
        self.assertIn("coverage_items", self.codes(validate_sufficiency(
            [false], [question], self.chunks, VERSION,
        )))
        model_only = replace(sufficient, provenance=replace(PROVENANCE, method="llm_assisted"))
        self.assertIn("human_sufficiency", self.codes(validate_sufficiency(
            [model_only], [question], self.chunks, VERSION,
        )))


class SplittingTests(BenchmarkFixtures):
    def test_fixed_corpus_groups_overlaps_transitively_and_keeps_unrelated_spans_apart(self):
        first = self.question("one", self.first)
        overlap = self.question("two", self.overlap)
        linked = self.question("three", self.foreign, family_id=overlap.family_id)
        independent = self.question("four", self.unique)
        rows = [first, overlap, linked, independent]
        groups, reasons = connected_questions(rows, self.chunks, "fixed_corpus")
        self.assertIn(sorted([row.question_id for row in rows[:3]]), groups)
        self.assertIn([independent.question_id], groups)
        self.assertIn("overlapping_passages", reasons)
        plan = plan_split(rows, self.chunks, "fixed_corpus", seed=31)
        self.assertEqual(plan, plan_split(list(reversed(rows)), list(reversed(self.chunks)),
                                         "fixed_corpus", seed=31))
        self.assertEqual(sum(row["actual_count"] for row in plan["splits"].values()), 4)
        split_rows = [replace(first, split="train"), replace(overlap, split="test")]
        self.assertIn("cross_split_component", self.codes(self.findings(split_rows)))

    def test_unseen_document_groups_multidocument_questions_and_provenance(self):
        question_a = self.question("a", self.repeated)
        question_b = self.question("b", self.foreign)
        bridge = self.question(
            "bridge", category="multi_hop", answerability="multiple_documents",
            gold_evidence_groups=[EvidenceGroup("join", [
                self.evidence(self.first, "left"), self.evidence(self.foreign, "right")
            ])],
        )
        question_c = self.question("c", self.third)
        rows = [question_a, question_b, bridge, question_c]
        plan = plan_split(rows, self.chunks, "unseen_document", seed=10)
        self.assertIn(sorted(row.question_id for row in rows[:3]),
                      [part["question_ids"] for part in plan["components"]])
        assignments = {qid: key for key, value in plan["splits"].items()
                       for qid in value["question_ids"]}
        assigned = [replace(row, split=assignments[row.question_id]) for row in rows]
        self.assertEqual(self.findings(assigned, "unseen_document", True), [])
        overlap = [replace(question_a, split="train"), replace(bridge, split="test")]
        self.assertIn("document_overlap",
                      self.codes(self.findings(overlap, "unseen_document")))

    def test_near_duplicates_are_grouped_even_without_shared_source(self):
        first = self.question("one", self.first,
                              question="Which fictional vessel delivered the paper lantern to Harbor Nine?")
        second = self.question("two", self.foreign,
                               question="Which fictional vessel delivered the paper lantern to Harbor Ten?")
        groups, reasons = connected_questions([first, second], self.chunks, "fixed_corpus")
        self.assertEqual(len(groups), 1)
        self.assertIn("near_duplicate_question", reasons)
        self.assertIn("potential_near_duplicate", self.codes(self.findings([first, second])))

    def test_identical_chunk_text_at_distinct_locations_stays_together(self):
        rows = [self.question("original", self.first),
                self.question("repeat", self.repeated)]
        self.assertNotEqual(self.first.chunk_id, self.repeated.chunk_id)
        groups, reasons = connected_questions(rows, self.chunks, "fixed_corpus")
        self.assertEqual(len(groups), 1)
        self.assertIn("identical_chunk_text", reasons)


class IntegrationTests(BenchmarkFixtures):
    def test_readonly_cli_plan_and_validate_never_rewrite_input_or_legacy_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            version = root / "benchmarks" / VERSION
            (version / "source/pdfs").mkdir(parents=True)
            for row in self.corpus.documents:
                path = version / "source/pdfs" / row.local_filename
                path.write_text(path.stem, encoding="utf-8")
            legacy = root / "data/evaluation/results.json"
            legacy.parent.mkdir(parents=True)
            legacy.write_bytes(b"historical artifact")
            (version / "corpus.json").write_text(json.dumps(asdict(self.corpus)))
            records = {
                "extracted/pages.json": self.pages,
                "extracted/chunks.json": self.chunks,
                "annotations/questions.json": [self.question("one"),
                                               self.question("two", self.foreign)],
            }
            for relative, rows in records.items():
                path = version / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"schema_version": 1, "benchmark_version": VERSION,
                                            "records": [asdict(row) for row in rows]}))
            before = {path: file_sha256(path) for path in root.rglob("*") if path.is_file()}
            with redirect_stdout(io.StringIO()) as stdout:
                status = check_directory(Namespace(
                    directory=version, command="plan-split", protocol="fixed_corpus",
                    seed=5, ratios=[0.6, 0.2, 0.2],
                ))
            self.assertEqual(status, 0)
            split = root / "split.json"
            split.write_text(stdout.getvalue())
            with redirect_stdout(io.StringIO()) as stdout:
                status = check_directory(Namespace(
                    directory=version, command="validate", protocol="fixed_corpus",
                    split_manifest=split,
                ))
            self.assertEqual(status, 0)
            self.assertEqual(json.loads(stdout.getvalue())["ordinary_retrieval_eligible"], 2)
            self.assertEqual(before, {path: file_sha256(path) for path in before})
            self.assertEqual(set(before) | {split},
                             {path for path in root.rglob("*") if path.is_file()})
