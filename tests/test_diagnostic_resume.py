"""Verify quota pauses and matching retries using only a local checkpoint."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from app.benchmark_data.identifiers import fingerprint
from app.evaluation.diagnostic_resume import dispatch_policy
from app.evaluation.provider_checkpoint import (
    Budget, CheckpointBlocked, DefinitelyNotSent, ModelSettings, Reply, open_checkpoint,
)


class DiagnosticResumeTests(unittest.TestCase):
    def test_pausing_before_reservation_and_reopening_does_not_repeat_a_completed_receipt(self):
        settings = ModelSettings("synthetic", "fixture", 0.0, 384, 13)
        transport = Mock(adapter_id="fixture", **{"send.return_value": Reply("{}")})
        budget = Budget(165, 85, 95)
        with TemporaryDirectory() as folder:
            ledger = Path(folder) / "checkpoint.sqlite"
            with open_checkpoint(ledger, "approval", budget, "fixture") as journal:
                self.assertEqual(dispatch_policy(journal.db, "job", "assessment", 0), "first_attempt")
                self.assertEqual(journal.accounting()["reserved_attempts"], 0)
            with open_checkpoint(ledger, "approval", budget, "fixture") as journal:
                journal.call("job", "assessment", 0, "fixture", "v2", settings, transport)
            with open_checkpoint(ledger, "approval", budget, "fixture") as journal:
                self.assertEqual(dispatch_policy(journal.db, "job", "assessment", 0), "checkpoint_replay")
                journal.call("job", "assessment", 0, "fixture", "v2", settings, transport)
                self.assertEqual(dispatch_policy(journal.db, "other-system", "assessment", 0), "first_attempt")
                self.assertEqual(journal.accounting()["reserved_attempts"], 1)
        self.assertEqual(transport.send.call_count, 1)

    def test_contingency_requires_explicit_certified_pre_dispatch_retry(self):
        settings = ModelSettings("synthetic", "fixture", 0.0, 384, 13)
        transport = Mock(adapter_id="fixture", **{"send.side_effect": DefinitelyNotSent()})
        with TemporaryDirectory() as folder:
            with open_checkpoint(Path(folder) / "checkpoint.sqlite", "approval", Budget(165, 85, 95), "fixture") as journal:
                with self.assertRaises(CheckpointBlocked):
                    journal.call("job", "assessment", 0, "fixture", "v2", settings, transport)
                with self.assertRaises(CheckpointBlocked):
                    dispatch_policy(journal.db, "job", "assessment", 0)
                journal.allow_retry(fingerprint(["job", "assessment", 0]), "Certified synthetic pre-dispatch failure")
                self.assertEqual(dispatch_policy(journal.db, "job", "assessment", 0), "certified_pre_dispatch_retry")

    def test_first_stage_limit_is_separate_from_contingency_allowance(self):
        with TemporaryDirectory() as folder:
            with open_checkpoint(Path(folder) / "checkpoint.sqlite", "approval", Budget(165, 85, 95), "fixture") as journal:
                with journal.db:
                    journal.db.executemany("INSERT INTO attempts(slot,stage,status) VALUES(?,'assessment','complete')",
                                           [(f"slot-{i}",) for i in range(70)])
                with self.assertRaisesRegex(CheckpointBlocked, "first-attempt stage"):
                    dispatch_policy(journal.db, "new-job", "assessment", 0)
                self.assertEqual(dispatch_policy(journal.db, "new-job", "generation", 0), "first_attempt")
