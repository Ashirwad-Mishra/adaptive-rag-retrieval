"""Single-worker, synthetic-only verification for the frozen Groq proposal."""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys
from time import perf_counter_ns, sleep

from dotenv import dotenv_values
import httpx

from app.adaptive.query_routing import Strategy
from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.evaluation.e2e_prepared import ASSESS_TEXT, GENERATE_TEXT, NO_CALLS, citation_probe
from app.evaluation.provider_checkpoint import (
    Budget, CheckpointBlocked, ModelSettings, Reply, open_checkpoint,
)
from app.evaluation.groq_receipt_guard import POLICY_VERSION, check_identity
from app.generation.grounded import GenerationInput, parse_response
from app.rag.evidence_context import EvidenceContext, EvidenceItem, Provenance, json_data
from app.rag.sufficiency import AssessmentInput, AlwaysSufficient, parse_assessment

ROOT = Path("data/experiments/phase4f3b")
ADDENDUM = ROOT / "groq-verification-2026-12-06T115816305232+0000-f88c6f736e"
FROZEN = ADDENDUM / "proposed-groq-config.json"
FIXTURE_ID = "synthetic-evidence-1"
FIXTURE_TEXT = "In this fictional test fixture, the test lantern is blue."
QUERY = "What color is the test lantern?"
PROBE = {
    "prompt_version": "synthetic-connectivity-v1",
    "max_completion_tokens": 384,
    "response_format": {"type": "json_schema", "json_schema": {"name": "synthetic_connectivity_v1",
        "strict": True, "schema": {"type": "object", "properties": {"status": {"type": "string", "enum": ["ok"]}},
                                     "required": ["status"], "additionalProperties": False}}},
}
RATE_NAME = re.compile(r"^(?:x-ratelimit-[a-z0-9-]+|retry-after|x-request-id)$", re.IGNORECASE)
SAFE_HEADER = re.compile(r"^[0-9a-zA-Z:,. _+-]{1,120}$")


class ProviderStop(Exception):
    """Fail closed after an uncertain or rejected request."""


class GroqSynthetic:
    adapter_id = "groq-synthetic-verification-v1"

    def __init__(self, client, config, run, previous_fingerprint):
        self.client = client
        self.config = config
        self.run = run
        self.previous_fingerprint = previous_fingerprint
        self.stage = None
        self.events = []

    def save(self, event):
        self.events.append(event)
        atomic_json(self.run / "provider-observations.json", {"observations": self.events})

    def send(self, prompt, settings, request_fingerprint):
        assert self.stage is not None
        label, stage_settings = self.stage
        event = {"stage": label, "request_fingerprint": request_fingerprint}
        parameters = {
            k: self.config[k] for k in ("model", "temperature", "seed", "n", "service_tier",
                                          "reasoning_effort", "include_reasoning", "stream")
        }
        parameters["messages"] = [{"role": "user", "content": prompt}]
        parameters["max_completion_tokens"] = settings.max_output_tokens
        parameters["response_format"] = stage_settings["response_format"]
        t0 = perf_counter_ns()
        try:
            response = self.client.post(self.config["endpoint"], json=parameters)
        except httpx.HTTPError as error:
            event.update(error=type(error).__name__, dispatch="uncertain", wall_ns=perf_counter_ns() - t0)
            self.save(event)
            raise ProviderStop("network outcome unconfirmed") from None
        event.update(http_status=response.status_code, dispatch="http_response_received", wall_ns=perf_counter_ns() - t0)
        event["rate_limit_and_request_headers"] = {
            k.lower(): v for k, v in response.headers.items() if RATE_NAME.fullmatch(k) and SAFE_HEADER.fullmatch(v)
        }
        if response.status_code != 200:
            problem = {}
            try:
                problem = response.json().get("error", {})
            except (ValueError, AttributeError):
                pass
            if isinstance(problem, dict):
                event["provider_error"] = {
                    k: value for k in ("type", "code")
                    if isinstance(value := problem.get(k), str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", value)
                }
            self.save(event)
            raise ProviderStop("provider returned a non-success status")
        try:
            data = response.json()
            choice = data["choices"][0]
            message = choice["message"]
            usage = data.get("usage") or {}
            details = usage.get("completion_tokens_details") or {}
            inputs = usage.get("prompt_tokens")
            outputs = usage.get("completion_tokens")
            event.update(
                returned_model=data.get("model"), system_fingerprint=data.get("system_fingerprint"),
                provider_response_id=data.get("id"), response_created_epoch=data.get("created"),
                provider_request_id=(data.get("x_groq") or {}).get("id") or response.headers.get("x-request-id"),
                finish_reason=choice.get("finish_reason"), usage=usage,
                reasoning_tokens=details.get("reasoning_tokens"),
            )
            event["fingerprint_warning"] = check_identity(
                settings.model, event["returned_model"], self.previous_fingerprint, event["system_fingerprint"]
            )
            text = message.get("content")
            if isinstance(text, str):
                event["synthetic_response_text"] = text
            if event["finish_reason"] != "stop" or not isinstance(text, str):
                raise ProviderStop("no complete structured content")
            reply = Reply(text, inputs, outputs, event["provider_request_id"])
        except (AttributeError, IndexError, KeyError, TypeError, ValueError, ProviderStop) as error:
            event["error"] = str(error) if isinstance(error, ProviderStop) else type(error).__name__
            self.save(event)
            raise ProviderStop("unusable provider receipt") from None
        self.save(event)
        return reply


def fixtures(config):
    supplied = {"evidence_id": FIXTURE_ID, "text": FIXTURE_TEXT}
    item = EvidenceItem(FIXTURE_ID, FIXTURE_TEXT, Provenance("synthetic-document", None, 1, "synthetic-chunk",
                                                            0, len(FIXTURE_TEXT)), Strategy.BM25, 0, 1, None)
    context = EvidenceContext((item,), (FIXTURE_ID,), (), (), json_data([supplied]))
    assessment = ASSESS_TEXT + "\nQuery JSON: " + json_data(QUERY) + "\nEvidence JSON array: " + context.payload
    generation = (GENERATE_TEXT + "\nQuery JSON: " + json_data(QUERY)
                  + "\nAnswer policy JSON: " + json_data({"allow_partial": False})
                  + "\nEvidence JSON array: " + context.payload)
    return context, [
        ("connectivity", "assessment", PROBE, 'Reply with exactly {"status":"ok"}.'),
        ("assessment", "assessment", config["assessment"], assessment),
        ("generation", "generation", config["generation"], generation),
    ]


def validate(label, text, context):
    if label == "connectivity":
        return json.loads(text) == {"status": "ok"}
    if label == "assessment":
        assessed = parse_assessment(text, context)
        return assessed.state.value == "sufficient" and assessed.supporting_ids == (FIXTURE_ID,)
    controlled = AlwaysSufficient().assess(AssessmentInput(QUERY, context, NO_CALLS))
    parsed = parse_response(text, GenerationInput(QUERY, context, controlled, False))
    audit = citation_probe(text, set(context.supplied_ids))
    return (parsed.status.value == "answered" and audit["valid"] == audit["total"] > 0
            and any("blue" in claim.text.lower() for claim in parsed.claims))


def has_headroom(event, prompt, max_output):
    fields = event["rate_limit_and_request_headers"]
    requests = fields.get("x-ratelimit-remaining-requests", "")
    tokens = fields.get("x-ratelimit-remaining-tokens", "")
    # Bound the synthetic ASCII prompt by its byte length, with margin for request framing.
    required = len(prompt.encode("utf-8")) + max_output + 256
    usage = event["usage"]
    return (requests.isdecimal() and int(requests) >= 1 and tokens.isdecimal() and int(tokens) >= required
            and type(usage.get("prompt_tokens")) is int and type(usage.get("completion_tokens")) is int
            and not fields.get("retry-after"))


PARENT = ROOT / "groq-synthetic-2026-12-06T121501408727+0000-b450dd69e6"


def recover_assessment():
    if len(check_seal(PARENT)) != 6 or len(check_seal(ADDENDUM)) != 6:
        raise ValueError("Prior inventory did not verify")
    observed = json.loads((PARENT / "provider-observations.json").read_bytes())["observations"]
    if [event["stage"] for event in observed] != ["connectivity", "assessment"]:
        raise ValueError("Unexpected parent stages")
    assessment = observed[1]
    database = (PARENT / "checkpoint.sqlite3").resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(database, uri=True) as db:
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Parent checkpoint failed integrity check")
        if db.execute("SELECT count(*) FROM attempts").fetchone() != (2,):
            raise ValueError("Parent attempt count changed")
        status, result = db.execute("SELECT status, result FROM slots WHERE request_sha=?",
                                   (assessment["request_fingerprint"],)).fetchone()
    reply = json.loads(result).get("reply", {}) if result else {}
    text = reply.get("text") or assessment.get("synthetic_response_text")
    return observed, status, text


def execute(run):
    prior, assessment_status, assessment_text = recover_assessment()
    config = json.loads(FROZEN.read_bytes())
    context, plan = fixtures(config)
    label, stage, proposal, prompt = plan[-1]
    assert label == stage == "generation"
    assert proposal["prompt_version"] == "grounded-generation-prompt-v2"
    assessed_ok = validate("assessment", assessment_text, context) if assessment_text else None
    atomic_json(run / "assessment-recovery.json", {
        "parent": PARENT.as_posix(), "request_fingerprint": prior[1]["request_fingerprint"],
        "checkpoint_status": assessment_status, "response_body_available": assessment_text is not None,
        "structured_assessment_passed": assessed_ok, "new_attempts_for_assessment": 0,
        "status": "locally_validated" if assessment_text else "response_body_not_archived",
    })
    key = dotenv_values(".env", interpolate=False).get("GROQ_API_KEY", "")
    masked_fingerprint = sha256((key[:4] + "..." + key[-4:]).encode("ascii")).hexdigest()
    if masked_fingerprint != "723882785bd3e9623cd4a196ab037af2b0e9b84d97ab0771b630468ff75fd7dc":
        raise SystemExit("Key did not match the previously verified project key.")
    assert config["endpoint"] == "https://api.groq.com/openai/v1/chat/completions"
    assert config["model"] == "openai/gpt-oss-120b"
    assert config["sdk_automatic_retries"] == 0
    if (run / "checkpoint.sqlite3").exists():
        raise SystemExit("Checkpoint already exists. Repeated dispatch forbidden.")
    if not has_headroom(prior[-1], prompt, proposal["max_completion_tokens"]):
        raise SystemExit("Previously reported rate-limit headers did not establish headroom for generation.")
    budget = Budget(1, 0, 1)
    identity = fingerprint([file_sha256(FROZEN), file_sha256(PARENT / "SHA256SUMS.txt"),
                            POLICY_VERSION, proposal, prompt, asdict(budget)])
    settings = ModelSettings(config["model"], POLICY_VERSION, config["temperature"],
                             proposal["max_completion_tokens"], config["seed"])
    transport = httpx.HTTPTransport(retries=0, trust_env=False)
    completed = None
    stop = None
    with httpx.Client(transport=transport, timeout=35, trust_env=False, follow_redirects=False,
                      headers={"Authorization": "Bearer " + key}) as client:
        adapter = GroqSynthetic(client, config, run, prior[-1]["system_fingerprint"])
        adapter.stage = (label, proposal)
        args = (label, stage, 0, prompt, proposal["prompt_version"], settings, adapter)
        try:
            with open_checkpoint(run / "checkpoint.sqlite3", identity, budget, adapter.adapter_id) as checkpoint:
                reply, receipt = checkpoint.call(*args)
            with open_checkpoint(run / "checkpoint.sqlite3", identity, budget, adapter.adapter_id) as checkpoint:
                replay, cached = checkpoint.call(*args)
            assert replay == reply and cached["reused"] and cached["provider_calls_this_run"] == 0
            try:
                passed = validate(label, reply.text, context)
            except (ValueError, TypeError, KeyError):
                passed = False
            completed = {"stage": label, "structured_fixture_passed": passed, "receipt": receipt,
                         "citation_audit": citation_probe(reply.text, set(context.supplied_ids)),
                         "checkpoint_replay_network_calls": cached["provider_calls_this_run"]}
        except CheckpointBlocked:
            stop = "Checkpoint rejected the provider receipt. No retry."
        with open_checkpoint(run / "checkpoint.sqlite3", identity, budget, adapter.adapter_id) as checkpoint:
            accounting = checkpoint.accounting()
    observations = prior + adapter.events
    usage = [event for event in observations if isinstance(event.get("usage"), dict)]
    totals = {field: sum(event["usage"][field] for event in usage if type(event["usage"].get(field)) is int)
              for field in ("prompt_tokens", "completion_tokens", "total_tokens")}
    reasoning = [event["reasoning_tokens"] for event in usage if type(event.get("reasoning_tokens")) is int]
    totals["reasoning_tokens_included_in_completion"] = sum(reasoning) if reasoning else None
    summary = {"guard_policy_version": POLICY_VERSION, "recovered_assessment_passed": assessed_ok,
               "generation": completed, "stop": stop, "checkpoint_accounting": accounting,
               "cumulative_reserved_attempts": 2 + accounting["reserved_attempts"], "new_provider_attempts": accounting["reserved_attempts"],
               "provider_http_responses": sum(event.get("http_status") is not None for event in observations),
               "usage_response_count": len(usage), "cumulative_usage": totals,
               "fingerprints": [event.get("system_fingerprint") for event in observations],
               "last_headers": observations[-1].get("rate_limit_and_request_headers"),
               "daily_token_headroom": None, "synthetic_only": True}
    atomic_json(run / "synthetic-results.json", summary)
    print(json.dumps(summary, indent=2))
