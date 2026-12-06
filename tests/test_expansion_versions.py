"""Regression tests for namespaced second-expansion recovery."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.expansion import (
    SECOND_VERSION, VERSION, keys_through, load_completed, progress, publish_checkpoint, run,
)
from app.benchmark_data.identifiers import file_sha256


class ExpansionVersionTests(unittest.TestCase):
    def test_second_version_recovers_its_own_checkpoint_keyspace(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / SECOND_VERSION
            intake = root / "intake/batch-01.json"
            atomic_json(intake, {"schema_version": 1})
            keys = keys_through(10, SECOND_VERSION)
            checkpoint = {
                "batch": 1, "status": "validated", "intake_sha256": file_sha256(intake),
                "items": [{"details": {"intake_key": key}} for key in keys],
                "completed_keys": keys, "remaining_keys": keys_through(100, SECOND_VERSION)[10:],
                "cumulative_statistics": {"total": 160},
            }
            publish_checkpoint(root, checkpoint)
            recovered = progress(root, load_completed(root))
            self.assertEqual(recovered["version"], SECOND_VERSION)
            self.assertEqual(recovered["completed_keys"], keys)
            self.assertEqual(recovered["remaining_keys"][0], "B011")
            self.assertEqual(recovered["latest_cumulative_statistics"]["total"], 160)
            self.assertFalse(set(keys).intersection(keys_through(10, VERSION)))

    def test_revisiting_a_completed_second_expansion_skips_sources(self):
        with tempfile.TemporaryDirectory() as temporary:
            release = Path(temporary)
            root = release / "expansion" / SECOND_VERSION
            output = root / "release"
            output.mkdir(parents=True)
            completed = [{"batch": i} for i in range(1, 11)]
            state = {"checkpoints": [{"batch": i} for i in range(1, 11)]}
            atomic_json(output / "cumulative-manifest.json", state)
            with (
                patch("app.benchmark_data.expansion.prior_collection",
                      return_value=([], [], {})) as prior,
                patch("app.benchmark_data.expansion.load_completed", return_value=completed),
                patch("app.benchmark_data.expansion.check_seal"),
                patch("app.benchmark_data.expansion.progress", return_value=state),
                patch("app.benchmark_data.expansion.Sources") as sources,
            ):
                self.assertEqual(run(release, 10, SECOND_VERSION), root)
                prior.assert_called_once_with(release, SECOND_VERSION)
                sources.assert_not_called()
