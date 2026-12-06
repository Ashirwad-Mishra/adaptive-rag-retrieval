"""Mocked acquisition tests. This suite makes no network requests."""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import asdict, replace
from pathlib import Path
from urllib.error import HTTPError

from app.benchmark_data.acquisition import (
    DOMAINS, Candidate, atomic_json, evaluate_file, run_acquisition, validate_plan,
)
from app.benchmark_data.corpus_release import export_release, nested_subsets
from app.benchmark_data.downloads import (
    AcquisitionError, PaperDownloader, validate_payload,
)
from app.benchmark_data.identifiers import document_id, file_sha256, text_sha256
from app.benchmark_data.schema import read_manifest

OFFICIAL = "https://aclanthology.org/fixture/"


def candidate(key: str = "fixture") -> Candidate:
    return Candidate(
        "test:" + key, "Synthetic Corpus Research Report", ["Fixture Author"],
        2025, "Fixture proceedings", "peer_reviewed", DOMAINS[0], [], None,
        "fixture:" + key, OFFICIAL, f"https://aclanthology.org/{key}.pdf", "public",
        "Synthetic fixture", "Test only", OFFICIAL, "selected", "pending",
        key + ".pdf",
    )


class FakeResponse(io.BytesIO):
    def __init__(self, content: bytes, content_type: str = "application/pdf"):
        super().__init__(content)
        self.headers = {"Content-Type": content_type,
                        "Content-Length": str(len(content))}


class FakeOpener:
    def __init__(self, outcomes):
        self.outcomes = iter(outcomes)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append((request.full_url, timeout))
        outcome = next(self.outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class NetworkValidationTests(unittest.TestCase):
    def test_returns_pdf_bytes_and_performs_robots_check(self):
        data = b"%PDF-1.7\nfixture"
        opener = FakeOpener([FakeResponse(b"User-agent: *\n"), FakeResponse(data)])
        download = PaperDownloader(opener=opener, interval=0)
        self.assertEqual(download.fetch(candidate().pdf_url), (data, candidate().pdf_url))
        self.assertEqual(opener.requests[0][0], "https://aclanthology.org/robots.txt")

    def test_retries_only_on_retryable_status_and_obeys_retry_after(self):
        url = candidate().pdf_url
        busy = HTTPError(url, 429, "slow down", {"Retry-After": "3"}, None)
        data = b"%PDF-1.7\nfixture"
        opener = FakeOpener([FakeResponse(b""), busy, FakeResponse(data)])
        sleeps = []
        download = PaperDownloader(opener=opener, interval=0, sleeper=sleeps.append)
        self.assertEqual(download.fetch(url)[0], data)
        self.assertIn(3.0, sleeps)
        self.assertEqual(len(opener.requests), 3)

    def test_rejects_non_pdf_oversized_and_robots_disallowed_content(self):
        with self.assertRaises(AcquisitionError):
            validate_payload(b"not a PDF")
        with self.assertRaises(AcquisitionError):
            validate_payload(b"%PDF-1.7" + b"A" * 100, max_bytes=100)
        opener = FakeOpener([FakeResponse(b"User-agent: *\nDisallow: /fixture.pdf")])
        download = PaperDownloader(opener=opener, interval=0)
        with self.assertRaisesRegex(AcquisitionError, "Robots"):
            download.fetch(candidate().pdf_url)

    def test_access_denial_does_not_retry(self):
        url = candidate().pdf_url
        denial = HTTPError(url, 403, "forbidden", {}, None)
        opener = FakeOpener([FakeResponse(b""), denial])
        with self.assertRaisesRegex(AcquisitionError, "HTTP 403"):
            PaperDownloader(opener=opener, interval=0).fetch(url)
        self.assertEqual(len(opener.requests), 2)


class ReleaseTests(unittest.TestCase):
    def test_rejects_duplicate_titles_before_acquisition(self):
        rows = [asdict(candidate("a")), asdict(candidate("b"))]
        with self.assertRaisesRegex(ValueError, "Duplicate title"):
            validate_plan({"schema_version": 1, "candidates": rows})

    def test_nested_subsets_are_stable_and_domain_balanced(self):
        rows = [
            {"document_id": document_id(text_sha256(f"{domain}-{index}")),
             "primary_domain": domain}
            for domain in DOMAINS for index in range(10)
        ]
        planned = nested_subsets(rows)
        self.assertEqual(planned, nested_subsets(list(reversed(rows))))
        groups = planned["subsets"]
        for size, each in ((10, 2), (25, 5), (50, 10)):
            self.assertEqual(groups[size]["actual_count"], size)
            self.assertEqual(set(groups[size]["domain_counts"].values()), {each})
        self.assertEqual(groups[10]["documents"], groups[25]["documents"][:10])
        self.assertEqual(groups[25]["documents"], groups[50]["documents"][:25])
        extended = rows + [
            {"document_id": document_id(text_sha256(f"{domain}-{index}")),
             "primary_domain": domain}
            for domain in DOMAINS for index in range(10, 20)
        ]
        future = nested_subsets(extended, sizes=(10, 25, 50, 100))
        self.assertEqual(future["subsets"][100]["actual_count"], 100)
        self.assertEqual(set(future["subsets"][100]["domain_counts"].values()), {20})

    def test_corrupt_pdf_rejected_even_with_valid_header(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "fixture.pdf"
            file.write_bytes(b"%PDF-1.7\nInvalid content.")
            result = evaluate_file(file, candidate(), {})
            self.assertEqual(result["status"], "rejected")
            self.assertIn("threshold", result["reason"])

    def test_validated_pdf_hash_duplicates_use_exact_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "fixture.pdf"
            file.write_bytes(b"%PDF-1.7\nsynthetic")
            result = evaluate_file(file, candidate(), {file_sha256(file): "ref"})
            self.assertEqual(result["duplicate_status"], "duplicate_bytes")
            self.assertIn("candidate ref", result["reason"])

    def test_resume_generates_manifest_and_does_not_touch_synthetic_history(self):
        import pymupdf

        with pymupdf.open() as fixture:
            for _ in range(6):
                page = fixture.new_page()
                page.insert_text((35, 35), "Synthetic Corpus Research Report")
                body = "A synthetic sentence for validating extracted text in local tests."
                for line in range(25):
                    page.insert_text((35, 55 + 16 * line), body, fontsize=9)
            pdf = fixture.tobytes()

        class FakeDownload:
            def __init__(self):
                self.calls = 0

            def fetch(self, url):
                self.calls += 1
                return pdf, url

        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            before = base / "historical.pdf"
            before.write_bytes(b"untouched historical artifact")
            historical_hash = file_sha256(before)
            release = base / "fixture-v1"
            row = candidate()
            atomic_json(release / "candidate-manifest.json", {
                "schema_version": 1, "benchmark_version": release.name,
                "candidates": [asdict(row)],
            })
            downloader = FakeDownload()
            with redirect_stdout(io.StringIO()):
                rows, state = run_acquisition(release, downloader)
                run_acquisition(release, downloader)
            self.assertEqual(downloader.calls, 1)
            self.assertEqual(export_release(release, rows, state), 1)
            manifest = read_manifest(release / "corpus.json")
            staged = release / "source/pdfs" / row.local_filename
            self.assertEqual(manifest.documents[0].document_id,
                             document_id(file_sha256(staged)))
            self.assertEqual(file_sha256(before), historical_hash)
            self.assertIn(file_sha256(staged),
                          (release / "SHA256SUMS.txt").read_text(encoding="utf-8"))
            staged.write_bytes(b"altered")
            with self.assertRaisesRegex(ValueError, "changed since acquisition"):
                run_acquisition(release, downloader)
