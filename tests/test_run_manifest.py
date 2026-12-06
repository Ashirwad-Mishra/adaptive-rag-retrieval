import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.adaptive.features import FEATURE_SCHEMA_VERSION
from app.evaluation.evaluate_retrievers import evaluate
from app.evaluation.run_manifest import experiment_run, write_json
from app.retrieval.existing_index import INDEX_FILES, collection_metadata
from support import document


class ManifestTests(unittest.TestCase):
    def setUp(self):
        git = patch(
            "app.evaluation.run_manifest.git_state",
            return_value={"commit": "synthetic-commit", "dirty": True},
        )
        git.start()
        self.addCleanup(git.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.dataset = self.root / "questions.json"
        self.dataset_bytes = b'[{"question": "synthetic"}]\n'
        self.dataset.write_bytes(self.dataset_bytes)
        self.runs = self.root / "runs"

    def open_run(self):
        return experiment_run(
            dataset=self.dataset,
            dataset_bytes=self.dataset_bytes,
            corpus={"pdf_sha256": {"synthetic.pdf": "synthetic"}},
            runs_dir=self.runs,
        )

    def manifest(self, run):
        return json.loads((run / "manifest.json").read_text(encoding="utf-8"))

    def test_run_ids_are_unique_and_manifest_hashes_exact_bytes(self):
        with self.open_run() as first:
            self.assertEqual(self.manifest(first)["status"], "running")
        with self.open_run() as second:
            pass
        self.assertNotEqual(first, second)
        for run in (first, second):
            manifest = self.manifest(run)
            self.assertEqual(manifest["run_id"], run.name)
            self.assertEqual(manifest["status"], "completed")
            self.assertEqual(manifest["dataset"]["path"], str(self.dataset.resolve()))
            self.assertEqual(
                manifest["dataset"]["sha256"], sha256(self.dataset_bytes).hexdigest()
            )
            self.assertEqual(manifest["feature_schema_version"], FEATURE_SCHEMA_VERSION)
            self.assertEqual(manifest["configuration"]["hybrid"]["rrf_constant"], 60)
            self.assertTrue(manifest["git"]["dirty"])

    def test_exclusive_output_writes_do_not_overwrite_existing_files(self):
        with self.open_run() as run:
            path = run / "adaptive_results.json"
            write_json(path, {"original": True})
            with self.assertRaises(FileExistsError):
                write_json(path, {"original": False})
        self.assertEqual(json.loads(path.read_bytes()), {"original": True})

    def test_manifest_excludes_environment_secrets_and_exception_details(self):
        secret = "synthetic-secret-should-never-appear"
        with patch.dict(os.environ, {"OPENAI_API_KEY": secret}):
            with self.assertRaises(RuntimeError):
                with self.open_run() as run:
                    raise RuntimeError(secret)
        raw = (run / "manifest.json").read_text(encoding="utf-8")
        self.assertNotIn(secret, raw)
        self.assertNotIn("OPENAI_API_KEY", raw)
        failed = json.loads(raw)
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["error_type"], "RuntimeError")

    def test_evaluation_wiring_leaves_historical_artifacts_and_index_untouched(self):
        # The database contains only synthetic metadata. No Chroma client is opened.
        documents = self.root / "documents"
        documents.mkdir()
        pdf = documents / "synthetic.pdf"
        pdf.write_bytes(b"mock document source for fingerprinting")
        index = self.root / "chroma"
        index.mkdir()
        database = index / "chroma.sqlite3"
        segment_id = "f7b916e2-22d9-4479-a7ab-faadde7230cd"
        segment = index / segment_id
        segment.mkdir()
        for name in INDEX_FILES:
            (segment / name).write_bytes(b"synthetic index component")
        schema = {
            "keys": {"#embedding": {"float_list": {"vector_index": {
                "config": {"space": "l2", "hnsw": {"ef_search": 100}}
            }}}}
        }
        with closing(sqlite3.connect(database)) as connection:
            connection.execute(
                "CREATE TABLE collections (id, name, dimension, schema_str)"
            )
            connection.execute("CREATE TABLE segments (id, collection, scope)")
            connection.execute(
                "INSERT INTO collections VALUES (?, ?, ?, ?)",
                ("fixture", "adaptive_rag_experiment", 384, json.dumps(schema)),
            )
            connection.execute(
                "INSERT INTO segments VALUES (?, ?, ?)",
                (segment_id, "fixture", "VECTOR"),
            )
            connection.commit()

        historical = {
            self.root / "adaptive_results.json": b"historical results",
            self.root / "feature_dataset.json": b"historical features",
            self.root / "results.json": b"historical page results",
        }
        for path, content in historical.items():
            path.write_bytes(content)
        historical[database] = database.read_bytes()
        historical.update({path: path.read_bytes() for path in segment.iterdir()})
        historical[self.dataset] = self.dataset_bytes
        historical[pdf] = pdf.read_bytes()
        fake_corpus = {
            "vector_store": SimpleNamespace(_client=Mock()),
            "chunks": [document("fixture")],
        }
        with (
            patch("app.evaluation.evaluate_retrievers.build_corpus", return_value=fake_corpus) as build,
            patch("app.evaluation.evaluate_retrievers.evaluate_rankings",
                  return_value=({"train_question_count": 1}, [])),
            redirect_stdout(io.StringIO()),
        ):
            report = evaluate(
                self.dataset, documents_dir=documents, index_dir=index, runs_dir=self.runs
            )
        run = self.runs / report["run_id"]
        self.assertEqual(self.manifest(run)["corpus"]["chroma"]["distance_space"], "l2")
        self.assertEqual(self.manifest(run)["corpus"]["pdf_sha256"]["synthetic.pdf"],
                         sha256(historical[pdf]).hexdigest())
        self.assertTrue(build.call_args.kwargs["use_existing_index"])
        self.assertNotEqual(Path(build.call_args.kwargs["persist_directory"]), index)
        fake_corpus["vector_store"]._client.close.assert_called_once_with()
        self.assertTrue((run / "adaptive_results.json").is_file())
        self.assertTrue((run / "feature_dataset.json").is_file())
        for path, content in historical.items():
            self.assertEqual(path.read_bytes(), content)

        (segment / "header.bin").unlink()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            collection_metadata(index, "adaptive_rag_experiment")
