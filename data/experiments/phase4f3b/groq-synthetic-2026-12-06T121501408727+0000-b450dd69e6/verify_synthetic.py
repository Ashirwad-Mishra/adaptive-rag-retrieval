"""Single-worker, synthetic-only verification for the frozen Groq proposal."""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re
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

    def __init__(self, client, config, run):
        self.client = client
        self.config = config
        self.run = run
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
            earlier = self.events[0].get("system_fingerprint") if self.events else None
            if event["returned_model"] != settings.model or (
                    earlier and event["system_fingerprint"] and earlier != event["system_fingerprint"]):
                raise ProviderStop("model or fingerprint changed")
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


def execute(run):
    assert len(check_seal(ADDENDUM)) == 6
    config = json.loads(FROZEN.read_bytes())
    context, plan = fixtures(config)
    key = dotenv_values(".env", interpolate=False).get("GROQ_API_KEY", "")
    masked_fingerprint = sha256((key[:4] + "..." + key[-4:]).encode("ascii")).hexdigest()
    if masked_fingerprint != "723882785bd3e9623cd4a196ab037af2b0e9b84d97ab0771b630468ff75fd7dc":
        raise SystemExit("Key did not match the masked project key.")
    if (run / "checkpoint.sqlite3").exists():
        raise SystemExit("An existing verification has a checkpoint. Inspect it without dispatching.")
    assert config["endpoint"] == "https://api.groq.com/openai/v1/chat/completions"
    assert config["model"] == "openai/gpt-oss-120b"
    assert config["sdk_automatic_retries"] == 0
    hard_budget = Budget(6, 6, 6)
    identity = fingerprint([file_sha256(FROZEN), plan, "synthetic-only", asdict(hard_budget)])
    transport = httpx.HTTPTransport(retries=0, trust_env=False)
    done = []
    stop = None
    with httpx.Client(transport=transport, timeout=35, trust_env=False, follow_redirects=False,
                      headers={"Authorization": "Bearer " + key}, event_hooks=None) as client:
        adapter = GroqSynthetic(client, config, run)
        for ordinal, (label, stage, proposal, prompt) in enumerate(plan):
            if adapter.events and not has_headroom(adapter.events[-1], prompt, proposal["max_completion_tokens"]):
                stop = "Provider headers or usage did not establish headroom for next request."
                break
            if ordinal:
                sleep(3)
            adapter.stage = (label, proposal)
            settings = ModelSettings(config["model"], "frozen-request-model-id", config["temperature"],
                                     proposal["max_completion_tokens"], config["seed"])
            arguments = (label, stage, 0, prompt, proposal["prompt_version"], settings, adapter)
            try:
                with open_checkpoint(run / "checkpoint.sqlite3", identity, hard_budget, adapter.adapter_id) as checkpoint:
                    reply, receipt = checkpoint.call(*arguments)
                with open_checkpoint(run / "checkpoint.sqlite3", identity, hard_budget, adapter.adapter_id) as checkpoint:
                    replay, cached = checkpoint.call(*arguments)
                assert replay == reply and cached["reused"] and cached["provider_calls_this_run"] == 0
                try:
                    valid = validate(label, reply.text, context)
                except (ValueError, TypeError, KeyError):
                    valid = False
                done.append({"stage": label, "structured_fixture_passed": valid, "receipt": receipt,
                             "checkpoint_replay_network_calls": cached["provider_calls_this_run"]})
                if not valid:
                    stop = "The returned structured response did not pass its synthetic fixture."
                    break
            except CheckpointBlocked:
                stop = "Checkpoint blocked further dispatch after a failed or uncertain provider attempt."
                break
        with open_checkpoint(run / "checkpoint.sqlite3", identity, hard_budget, adapter.adapter_id) as checkpoint:
            accounting = checkpoint.accounting()
    summary = {"completed": done, "stop": stop, "checkpoint_accounting": accounting,
               "provider_http_responses": sum(e.get("http_status") is not None for e in adapter.events),
               "attempts_reserved": accounting["reserved_attempts"], "synthetic_only": True}
    atomic_json(run / "synthetic-results.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    execute(Path(sys.argv[1]))
