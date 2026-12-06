"""One explicitly authorized synthetic assessment under the v2 receipt guard."""

from hashlib import sha256
from pathlib import Path
import json
import runpy
import sys

from dotenv import dotenv_values
import httpx

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.evaluation.groq_receipt_guard import POLICY_VERSION
from app.evaluation.provider_checkpoint import Budget, CheckpointBlocked, ModelSettings, open_checkpoint
from app.rag.sufficiency import parse_assessment

PARENT = Path("data/experiments/phase4f3b/groq-synthetic-v2-2026-12-06T122138073172+0000-b491df8cba")


def main(run):
    assert len(check_seal(PARENT)) == 11
    parent = json.loads((PARENT / "synthetic-results.json").read_bytes())
    assert parent["cumulative_reserved_attempts"] == 3
    assert parent["generation"]["structured_fixture_passed"]
    prior_event = json.loads((PARENT / "provider-observations.json").read_bytes())["observations"][-1]
    helper = runpy.run_path(str(PARENT / "verify_synthetic_v2.py"))
    frozen = helper["FROZEN"]
    assert len(check_seal(frozen.parent)) == 6
    config = json.loads(frozen.read_bytes())
    context, plan = helper["fixtures"](config)
    label, stage, proposal, prompt = plan[1]
    assert label == stage == "assessment"
    assert proposal["prompt_version"] == "evidence-assessment-prompt-v2"
    assert config["endpoint"] == "https://api.groq.com/openai/v1/chat/completions"
    assert config["model"] == "openai/gpt-oss-120b"
    assert config["sdk_automatic_retries"] == 0
    assert helper["has_headroom"](prior_event, prompt, proposal["max_completion_tokens"])
    key = dotenv_values(".env", interpolate=False).get("GROQ_API_KEY", "")
    masked = sha256((key[:4] + "..." + key[-4:]).encode("ascii")).hexdigest()
    if masked != "723882785bd3e9623cd4a196ab037af2b0e9b84d97ab0771b630468ff75fd7dc":
        raise SystemExit("Existing project key no longer matches the verified masked identifier.")
    checkpoint_path = run / "checkpoint.sqlite3"
    if checkpoint_path.exists():
        raise SystemExit("An existing assessment checkpoint prevents another dispatch.")
    identity = fingerprint([file_sha256(PARENT / "SHA256SUMS.txt"), file_sha256(frozen), POLICY_VERSION,
                            prompt, proposal, "authorized-new-synthetic-assessment"])
    settings = ModelSettings(config["model"], POLICY_VERSION, config["temperature"],
                             proposal["max_completion_tokens"], config["seed"])
    budget = Budget(1, 1, 0)
    transport = httpx.HTTPTransport(retries=0, trust_env=False)
    outcome = None
    with httpx.Client(transport=transport, timeout=35, trust_env=False, follow_redirects=False,
                      headers={"Authorization": "Bearer " + key}) as client:
        adapter = helper["GroqSynthetic"](client, config, run, prior_event["system_fingerprint"])
        adapter.stage = (label, proposal)
        args = ("new-authorized-assessment", stage, 0, prompt, proposal["prompt_version"], settings, adapter)
        try:
            with open_checkpoint(checkpoint_path, identity, budget, adapter.adapter_id) as journal:
                reply, receipt = journal.call(*args)
            with open_checkpoint(checkpoint_path, identity, budget, adapter.adapter_id) as journal:
                replay, cached = journal.call(*args)
            assert replay == reply and cached["provider_calls_this_run"] == 0 and cached["reused"]
            try:
                parsed = parse_assessment(reply.text, context)
                valid = helper["validate"](label, reply.text, context)
                outcome = {"structured_fixture_passed": valid, "decision": parsed.state.value,
                           "supporting_ids": parsed.supporting_ids, "receipt": receipt,
                           "checkpoint_replay_network_calls": cached["provider_calls_this_run"],
                           "body_preserved": True}
            except (ValueError, TypeError, KeyError):
                outcome = {"structured_fixture_passed": False, "receipt": receipt, "body_preserved": True}
        except CheckpointBlocked:
            outcome = {"structured_fixture_passed": None, "stop": "Receipt rejected. No retry."}
        with open_checkpoint(checkpoint_path, identity, budget, adapter.adapter_id) as journal:
            accounting = journal.accounting()
    prior_usage = parent["cumulative_usage"]
    incremental = [event["usage"] for event in adapter.events if isinstance(event.get("usage"), dict)]
    combined = {field: prior_usage[field] + sum(u.get(field, 0) for u in incremental)
                for field in ("prompt_tokens", "completion_tokens", "total_tokens")}
    reported_reasoning = [event["reasoning_tokens"] for event in adapter.events
                          if type(event.get("reasoning_tokens")) is int]
    combined["reasoning_tokens_included_in_completion"] = (
        prior_usage["reasoning_tokens_included_in_completion"] + sum(reported_reasoning))
    observation = adapter.events[-1] if adapter.events else {}
    summary = {"assessment": outcome, "additional_attempts": accounting["reserved_attempts"],
               "cumulative_attempts": 3 + accounting["reserved_attempts"],
               "cumulative_usage": combined, "additional_usage": observation.get("usage"),
               "additional_reasoning_tokens": observation.get("reasoning_tokens"),
               "additional_model": observation.get("returned_model"),
               "additional_fingerprint": observation.get("system_fingerprint"),
               "additional_fingerprint_warning": observation.get("fingerprint_warning"),
               "finish_reason": observation.get("finish_reason"),
               "last_rate_headers": observation.get("rate_limit_and_request_headers"),
               "daily_token_headroom": None, "checkpoint_accounting": accounting}
    atomic_json(run / "assessment-results.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
