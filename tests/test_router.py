import io
import tempfile
import unittest
from contextlib import redirect_stdout
from hashlib import sha256
from json import dumps
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.adaptive.feature_dataset import feature_dataset, load_feature_dataset
from app.adaptive.features import FEATURE_NAMES, FEATURE_SCHEMA_VERSION
from app.adaptive.router import DecisionTreeRouter
from app.evaluation.evaluate_retrievers import evaluate_rankings
from app.evaluation.run_manifest import write_json
from app.rag.pipeline import RAGPipeline
from support import DenseSearch, LexicalSearch, document, result


def feature_row(label="dense", split="train", reverse=False, value=0.0):
    features = dict.fromkeys(FEATURE_NAMES, 0.0)
    features["dense_score_gap"] = value
    if reverse:
        features = dict(reversed(list(features.items())))
    return {"split": split, "features": features, "best_retriever": label}


class RouterTests(unittest.TestCase):
    def test_only_explicit_training_rows_are_fitted(self):
        train = feature_row()
        test_rows = [feature_row("hybrid", "test")] * 10
        router = DecisionTreeRouter().fit(
            [train, *test_rows], schema_version=FEATURE_SCHEMA_VERSION
        )
        self.assertEqual(router.predict_one(train["features"]), "dense")
        self.assertIsNone(router.model)

    def test_missing_and_unknown_split_raise(self):
        missing = feature_row()
        del missing["split"]
        for row in (missing, feature_row(split="validation")):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "split"):
                DecisionTreeRouter().fit([row], schema_version=FEATURE_SCHEMA_VERSION)

    def test_no_train_rows_raise(self):
        with self.assertRaisesRegex(ValueError, "No explicitly marked"):
            DecisionTreeRouter().fit(
                [feature_row(split="test")], schema_version=FEATURE_SCHEMA_VERSION
            )

    def test_fit_and_prediction_share_order(self):
        dense = feature_row(reverse=True)
        bm25 = feature_row("bm25", value=5)
        router = DecisionTreeRouter().fit(
            [dense, bm25], schema_version=FEATURE_SCHEMA_VERSION
        )
        self.assertEqual(router.predict_one(feature_row()["features"]), "dense")
        prediction = router.predict_one(dict(reversed(list(bm25["features"].items()))))
        self.assertEqual(prediction, "bm25")

    def test_unsupported_schema_version_rejected_in_file_and_router(self):
        row = feature_row()
        with self.assertRaisesRegex(ValueError, "schema version"):
            DecisionTreeRouter().fit([row], schema_version=987)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "features.json"
            payload = feature_dataset([row])
            payload["feature_schema_version"] = 987
            write_json(path, payload)
            with self.assertRaisesRegex(ValueError, "schema version"):
                load_feature_dataset(path)

    def test_unknown_legacy_file_and_wrong_declared_order_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            legacy = folder / "legacy.json"
            legacy.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "audited baseline"):
                load_feature_dataset(legacy)
            payload = feature_dataset([feature_row()])
            payload["feature_names"].reverse()
            path = folder / "reordered.json"
            write_json(path, payload)
            with self.assertRaisesRegex(ValueError, "canonical feature order"):
                load_feature_dataset(path)

    def test_verified_legacy_file_is_wrapped_without_changing_features(self):
        row = feature_row()
        row["features"]["dense_top_score"] = -0.75
        data = dumps([row]).encode("utf-8")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "features.json"
            path.write_bytes(data)
            with patch(
                "app.adaptive.feature_dataset.LEGACY_BASELINE_SHA256",
                sha256(data).hexdigest(),
            ):
                self.assertEqual(load_feature_dataset(path), feature_dataset([row]))
            self.assertEqual(path.read_bytes(), data)

    def test_interactive_query_and_evaluator_use_identical_features_and_prediction(self):
        gold, other = document("gold"), document("other")
        questions = [
            {"id": "a", "question": "query A", "split": "train"},
            {"id": "b", "question": "query B", "split": "train"},
            {"id": "c", "question": "query C", "split": "test"},
        ]
        for item in questions:
            item.update(category="synthetic", relevant_chunks=["gold"])
        dense = DenseSearch({
            "query A": [(gold, 0.1), (other, 2.0)],
            "query B": [(other, 0.1), (gold, 0.2)],
            "query C": [(other, 0.1), (gold, 0.2)],
        })
        dense._collection = SimpleNamespace(count=lambda: 2)
        bm25 = LexicalSearch({
            "query A": [result(other, 3), result(gold, 2)],
            "query B": [result(gold, 10), result(other, 2)],
            "query C": [result(gold, 10), result(other, 2)],
        })
        hybrid = LexicalSearch({
            item["question"]: [result(other, 0.02), result(gold, 0.01)]
            for item in questions
        })
        corpus = {
            "vector_store": dense, "bm25": bm25, "hybrid": hybrid,
            "pages": [gold], "chunks": [gold, other], "collection_name": "synthetic",
            "persist_directory": None,
        }
        with redirect_stdout(io.StringIO()):
            report, feature_rows = evaluate_rankings(corpus, questions)
        expected = report["test_results"][0]
        pipeline = RAGPipeline.__new__(RAGPipeline)
        pipeline.k = 5
        pipeline.vector_store = dense
        pipeline.bm25 = bm25
        pipeline.hybrid = hybrid
        pipeline.provider_name = "fake"
        pipeline.llm = Mock()
        pipeline.llm.generate.side_effect = ["SUFFICIENT", "Synthetic answer."]
        pipeline.llm.model_name.return_value = "fake"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "features.json"
            write_json(path, feature_dataset(feature_rows))
            pipeline.router = pipeline._load_router(path)
            actual = pipeline.query("query C")
        self.assertEqual(expected["features"], actual["features"])
        self.assertEqual(tuple(actual["features"]), FEATURE_NAMES)
        self.assertEqual(expected["adaptive"]["selected_retriever"], actual["retriever"])
        self.assertEqual(pipeline.llm.generate.call_count, 2)
