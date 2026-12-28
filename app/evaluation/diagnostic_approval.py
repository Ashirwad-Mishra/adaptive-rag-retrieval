"""Exact-content binding for the eight-question diagnostic; no network entry point."""

from pathlib import Path
import json

from app.benchmark_data.identifiers import file_sha256, fingerprint, text_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.diagnostic_resume import dispatch_policy
from app.evaluation.e2e_prepared import ASSESS_PROMPT, ASSESS_TEXT, GENERATE_PROMPT, GENERATE_TEXT, SYSTEMS
from app.evaluation.provider_checkpoint import Budget, CheckpointBlocked, open_checkpoint
from app.rag.evidence_context import json_data


class Scope:
    def __init__(self, path: Path):
        self.digest = file_sha256(path)
        self.data = read_json(path)
        self.jobs = self.data["jobs"]
        self.questions = {row["question_id"]: row for row in self.data["questions"]}
        self.passages = {row["evidence_id"]: row for row in self.data["spans"]}
        self.contexts = {}
        for context in self.data["contexts"]:
            key = context["question_id"], context["system"], context["payload_sha256"]
            self.contexts.setdefault(key, []).append(context)
        if (len(self.jobs) != 64 or len(self.questions) != 8 or len(self.passages) != 101
                or len(self.data["contexts"]) != 96
                or {(row["question_id"], row["system"]) for row in self.jobs}
                != {(qid, system) for qid in self.questions for system in SYSTEMS}
                or any(row["partition"] not in {"train", "validation"} for row in self.questions.values())):
            raise ValueError("Diagnostic scope differs")

    def outbound(self, job, stage, ordinal, prompt):
        question = self.questions[job["question_id"]]
        if stage not in {"assessment", "generation"}:
            raise CheckpointBlocked("Unrecognized diagnostic stage")
        prefix = ASSESS_TEXT if stage == "assessment" else GENERATE_TEXT
        prefix += "\nQuery JSON: " + json_data(question["question_text_local_only"])
        if stage == "generation":
            prefix += "\nAnswer policy JSON: " + json_data({"allow_partial": False})
        header, separator, payload = prompt.partition("\nEvidence JSON array: ")
        if not separator or header != prefix or question["question_version"] != job["question_version"]:
            raise CheckpointBlocked("Outbound question, version, prompt or policy differs")
        digest = text_sha256(payload)
        if digest not in job["allowed_context_hashes"]:
            raise CheckpointBlocked("Context is outside the approved job")
        variants = self.contexts[job["question_id"], job["system"], digest]
        if stage == "assessment":
            variants = [row for row in variants if row["round"] == ordinal
                        and ordinal < job["first_attempt_upper_bound"]["assessment"]]
        elif ordinal != 0:
            variants = []
        evidence = json.loads(payload)
        ids = [row["evidence_id"] for row in evidence]
        matches = [row for row in variants if row["evidence_ids"] == ids]
        if not matches:
            raise CheckpointBlocked("Outbound stage or ordered passage membership differs")
        for item in evidence:
            source = self.passages[item["evidence_id"]]
            if item["source"] != source["source"] or item["text"] != source["exact_span_local_only"]:
                raise CheckpointBlocked("Exact outbound evidence or source differs")
        docs = sorted({item["source"]["document_id"] for item in evidence})
        attribution = [{"document_id": doc, **self.data["outbound_attribution"][doc]} for doc in docs]
        outbound = prompt + "\nSource attribution JSON: " + json_data(attribution)
        digest = text_sha256(outbound)
        for row in matches:
            expected = row["request_reservations"][stage]
            if digest == expected["outbound_text_sha256"] and len(outbound.encode("utf-8")) == expected["outbound_utf8_bytes"]:
                return outbound, expected["phase3_planning_reservation"]
        raise CheckpointBlocked("Outbound prompt and attribution hash differs")


class PreSendCheckpoint:
    """Use PreparedRunner with the existing journal, exact-content gate and quota callback."""

    def __init__(self, journal, scope, admit):
        self.journal = journal
        self.scope = scope
        self.admit = admit
        self.current = None
        self.job = journal.job
        self.save_job = journal.save_job
        self.accounting = journal.accounting

    def call(self, job, stage, ordinal, prompt, version, settings, transport):
        if self.current is None:
            raise CheckpointBlocked("A frozen diagnostic job must be bound before execution")
        runtime = self.scope.data["runtime"]
        stage_settings = self.scope.data["provider_settings"]
        if stage not in {"assessment", "generation"}:
            raise CheckpointBlocked("Unrecognized diagnostic stage")
        prompt_version = ASSESS_PROMPT if stage == "assessment" else GENERATE_PROMPT
        if (version != prompt_version or settings.model != runtime["model"]
                or settings.temperature != stage_settings["temperature"] or settings.seed != stage_settings["seed"]
                or settings.max_output_tokens != stage_settings[stage]["max_completion_tokens"]):
            raise CheckpointBlocked("Frozen provider settings differ")
        outbound, reservation = self.scope.outbound(self.current, stage, ordinal, prompt)
        decision = dispatch_policy(self.journal.db, job, stage, ordinal)
        if decision != "checkpoint_replay":
            counts = dict(self.journal.db.execute(
                "SELECT stage, COUNT(*) FROM (SELECT DISTINCT stage,slot FROM attempts) GROUP BY stage"))
            if decision == "first_attempt" and counts.get(stage, 0) >= self.scope.data["first_attempt_caps"][stage]:
                raise CheckpointBlocked("Eight-question first-attempt ceiling reached")
            self.admit(reservation)
        return self.journal.call(job, stage, ordinal, outbound, version, settings, transport)


def resume_approved(scope, authorization, path, transport, admit, runner_factory):
    """Wire existing runner and receipt-guarded transport only after externally recorded approval."""
    if (authorization.get("approval_scope_sha256") != scope.digest
            or authorization.get("dispatch_approved") is not True
            or authorization.get("free_project_confirmed") is not True
            or authorization.get("maximum_expenditure_inr") != 0
            or transport.adapter_id != "groq-diagnostic-receipt-guard-v2"):
        raise CheckpointBlocked("Exact-content approval and Free-project confirmation are required")
    cap = scope.data["first_attempt_caps"]
    contingency = scope.data["contingency_cap"]
    budget = Budget(cap["assessment"] + cap["generation"] + contingency,
                    cap["assessment"] + contingency, cap["generation"] + contingency)
    identity = fingerprint(["eight-question-diagnostic-v1", scope.digest, authorization])
    with open_checkpoint(path, identity, budget, transport.adapter_id) as journal:
        checkpoint = PreSendCheckpoint(journal, scope, admit)
        runner, questions = runner_factory(checkpoint, transport)
        for job in scope.jobs:
            checkpoint.current = job
            yield runner.run(questions[job["question_id"]], job["system"])
