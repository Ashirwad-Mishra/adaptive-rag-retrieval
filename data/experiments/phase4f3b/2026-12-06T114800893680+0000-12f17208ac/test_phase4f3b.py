"""Offline regressions for the Phase 4F.3B attempt ledger."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from app.evaluation.provider_checkpoint import (
    Budget,
    CheckpointBlocked,
    ModelSettings,
    Reply,
    open_checkpoint,
)


class AttemptLedgerTests(unittest.TestCase):
    def test_total_cap_survives_restart_and_completed_slots_do_not_dispatch(self):
        settings = ModelSettings("synthetic-only", "fixture", 0, 384, None)
        budget = Budget(total=30, assessment=30, generation=30)
        transport = Mock(adapter_id="fixture", **{"send.return_value": Reply("{}")})
        with TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint.sqlite3"
            with open_checkpoint(path, "synthetic-study", budget, transport.adapter_id) as journal:
                for number in range(29):
                    journal.call(f"job-{number}", "assessment", 0, "synthetic", "v2", settings, transport)

            with open_checkpoint(path, "synthetic-study", budget, transport.adapter_id) as journal:
                reply, cached = journal.call("job-0", "assessment", 0, "synthetic", "v2", settings, transport)
                self.assertTrue(cached["reused"])
                self.assertIsNone(reply.reported_input_tokens)
                self.assertIsNone(reply.reported_output_tokens)
                journal.call("job-29", "generation", 0, "synthetic", "v2", settings, transport)
                with self.assertRaisesRegex(CheckpointBlocked, "budget exhausted"):
                    journal.call("job-30", "generation", 0, "synthetic", "v2", settings, transport)
                self.assertEqual(journal.accounting()["reserved_attempts"], 30)
        self.assertEqual(transport.send.call_count, 30)