"""Local fixtures for the diagnostic approval and checkpoint boundary."""

import sqlite3
import unittest
from contextlib import closing

from app.benchmark_data.identifiers import text_sha256
from app.evaluation.diagnostic_approval import PreSendCheckpoint, Scope, resume_approved
from app.evaluation.e2e_prepared import ASSESS_PROMPT, ASSESS_TEXT
from app.evaluation.provider_checkpoint import Budget, CheckpointBlocked, ModelSettings, ProviderCheckpoint, Reply
from app.rag.evidence_context import json_data


class FixtureTransport:
    adapter_id = "fixture"

    def __init__(self):
        self.prompts = []

    def send(self, prompt, settings, request_fingerprint):
        self.prompts.append(prompt)
        return Reply("fixture")


class DiagnosticApprovalTest(unittest.TestCase):
    def setUp(self):
        self.scope = Scope.__new__(Scope)
        self.scope.digest = "scope-fixture"
        self.scope.questions = {"q": {"question_version": "v", "question_text_local_only": "Exact question?"}}
        self.scope.passages = {"ev": {"source": {"document_id": "doc"}, "exact_span_local_only": "Exact span."}}
        self.scope.data = {"runtime": {"model": "frozen"},
                           "provider_settings": {"temperature": 0, "seed": 13,
                                                 "assessment": {"max_completion_tokens": 384}},
                           "first_attempt_caps": {"assessment": 1}, "outbound_attribution": {"doc": {"title": "Title"}}}
        evidence = json_data([{"evidence_id": "ev", "source": {"document_id": "doc"}, "text": "Exact span."}])
        self.prompt = ASSESS_TEXT + '\nQuery JSON: "Exact question?"\nEvidence JSON array: ' + evidence
        self.outbound = self.prompt + '\nSource attribution JSON: [{"document_id":"doc","title":"Title"}]'
        context = text_sha256(evidence)
        self.scope.contexts = {("q", "query_only_assessed", context): [
            {"round": 0, "evidence_ids": ["ev"], "request_reservations": {"assessment": {
                "outbound_text_sha256": text_sha256(self.outbound),
                "outbound_utf8_bytes": len(self.outbound.encode()), "phase3_planning_reservation": 1234,
            }}}
        ]}
        self.job = {"question_id": "q", "question_version": "v", "system": "query_only_assessed",
                    "allowed_context_hashes": [context], "first_attempt_upper_bound": {"assessment": 1}}
        self.settings = ModelSettings("frozen", "fixed", 0, 384, 13)

    def test_quota_pause_does_not_reserve_then_completed_slot_replays(self):
        transport = FixtureTransport()
        with closing(sqlite3.connect(":memory:")) as db:
            journal = ProviderCheckpoint(db, "fixture", Budget(2, 2, 2), transport.adapter_id)
            def pause(_):
                raise CheckpointBlocked("quota pause")

            guard = PreSendCheckpoint(journal, self.scope, pause)
            guard.current = self.job
            with self.assertRaises(CheckpointBlocked):
                guard.call("job", "assessment", 0, self.prompt, ASSESS_PROMPT, self.settings, transport)
            self.assertEqual(journal.accounting()["reserved_attempts"], 0)
            reservations = []
            guard.admit = reservations.append
            for _ in range(2):
                guard.call("job", "assessment", 0, self.prompt, ASSESS_PROMPT, self.settings, transport)
            self.assertEqual(reservations, [1234])
            self.assertEqual(transport.prompts, [self.outbound])

    def test_prompt_and_attribution_are_exact(self):
        self.assertEqual(self.scope.outbound(self.job, "assessment", 0, self.prompt), (self.outbound, 1234))
        with self.assertRaises(CheckpointBlocked):
            self.scope.outbound(self.job, "assessment", 1, self.prompt)
        with self.assertRaises(CheckpointBlocked):
            self.scope.outbound(self.job, "assessment", 0, self.prompt.replace("Exact question?", "Changed?"))
        self.scope.data["outbound_attribution"]["doc"]["title"] = "Changed"
        with self.assertRaises(CheckpointBlocked):
            self.scope.outbound(self.job, "assessment", 0, self.prompt)

    def test_no_unapproved_resume(self):
        with self.assertRaises(CheckpointBlocked):
            list(resume_approved(self.scope, {}, None, FixtureTransport(), self.fail, self.fail))
