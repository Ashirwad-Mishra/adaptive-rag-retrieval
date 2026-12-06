"""Eight comparable end-to-end systems using an explicitly injected transport."""

from collections import defaultdict
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from time import perf_counter_ns

from app.adaptive.query_routing import FixedRouter, Strategy
from app.benchmark_data.identifiers import fingerprint
from app.evaluation.escalation_study_runtime import StudyLadder
from app.evaluation.provider_checkpoint import CheckpointBlocked, ModelSettings
from app.generation.grounded import GENERATION_INSTRUCTIONS, GenerationInput, generation_error, parse_response
from app.generation.structured import estimate_tokens, structured_object
from app.rag.adaptive_pipeline import abstain
from app.rag.context_policies_v2 import ORIGINAL, PACKERS, context_signature, pack, saturated_persistence
from app.rag.evidence_context import ContextLimits, json_data
from app.rag.query_routed import Evidence, Hit, QueryRoutedRetrieval, RetrievalAccounting
from app.rag.sufficiency import (
    ASSESSMENT_INSTRUCTIONS, AlwaysSufficient, AssessmentInput, AssessmentState, assessment_error, parse_assessment,
)

SCHEMA = "prepared-e2e-v1"
ASSESS_PROMPT = "evidence-assessment-prompt-v2"
GENERATE_PROMPT = "grounded-generation-prompt-v2"
ASSESS_TEXT = ASSESSMENT_INSTRUCTIONS.replace("evidence-assessment-prompt-v1", ASSESS_PROMPT)
GENERATE_TEXT = GENERATION_INSTRUCTIONS.replace("grounded-generation-prompt-v1", GENERATE_PROMPT)
SYSTEMS = ("fixed_dense", "fixed_bm25", "fixed_hybrid", "original_retrieval_aware", "query_only",
           "query_only_assessed", "query_only_escalation", "query_only_strict_abstention")
ASSESS_SYSTEMS = SYSTEMS[-3:]
ESCALATE_SYSTEMS = SYSTEMS[-2:]
NO_CALLS = RetrievalAccounting(0, 0, 0, 0, 0, ())
STAGES = ("preprocessing_ns", "feature_extraction_ns", "router_inference_ns", "initial_retrieval_ns",
          "assessment_ns", "escalation_retrieval_ns", "packing_ns", "generation_ns")


class OriginalExecutionFailure(RuntimeError):
    def __init__(self, operations):
        super().__init__("Original route failed during backend execution")
        self.operations = operations


def prompt_catalog() -> dict:
    return {"assessment": {"id": ASSESS_PROMPT, "instructions": ASSESS_TEXT,
                           "model_states": ["sufficient", "insufficient", "partially_sufficient", "uncertain"],
                           "runtime_only_state": "assessment_error",
                           "schema": {"state": "enum", "rationale": "nonempty string",
                                      "supporting_ids": "unique supplied IDs", "missing_information": "string array",
                                      "unresolved_requirements": "string array", "contradictory_ids": "unique supplied IDs",
                                      "confidence": "null or uncalibrated number in [0,1]"}},
            "generation": {"id": GENERATE_PROMPT, "instructions": GENERATE_TEXT,
                           "schema": {"status": ["answered", "partially_answered", "abstained"],
                                      "claims": [{"text": "nonempty string", "evidence_ids": "unique supplied IDs"}],
                                      "unresolved": "string array"}, "runtime_only_state": "generation_error"}}


@dataclass(frozen=True)
class Question:
    identifier: str
    version: str
    partition: str
    query: str


@dataclass(frozen=True)
class RunConfig:
    generation: ModelSettings
    assessment: ModelSettings
    packer: str = ORIGINAL
    context: ContextLimits = ContextLimits()
    max_rounds: int = 2
    max_backend_calls: int = 6
    max_assessments: int = 3
    safe_saturation_stop: bool = True

    def __post_init__(self):
        if self.packer not in PACKERS or self.max_rounds not in range(3) or self.max_assessments not in range(1, 4):
            raise ValueError("Invalid packing, assessment or escalation configuration")
        if type(self.max_backend_calls) is not int or self.max_backend_calls < 0:
            raise ValueError("Backend budget needs a nonnegative integer")


@contextmanager
def measure(timings, name):
    started = perf_counter_ns()
    try:
        yield
    finally:
        timings[name] += perf_counter_ns() - started


def citation_probe(raw: str, allowed: set) -> dict:
    try:
        packet = structured_object(raw, {"status", "claims", "unresolved"})
        if not isinstance(packet["claims"], list):
            raise ValueError("Missing claims")
        groups = [claim.get("evidence_ids") for claim in packet["claims"] if isinstance(claim, dict)]
        if len(groups) != len(packet["claims"]) or any(not isinstance(items, list) for items in groups):
            raise ValueError("Malformed citations")
    except ValueError:
        return {"parseable": False, "valid": None, "total": None, "claims_with_citation": None, "claims": None}
    refs = [reference for group in groups for reference in group]
    return {"parseable": True, "valid": sum(isinstance(reference, str) and reference in allowed for reference in refs),
            "total": len(refs), "claims_with_citation": sum(bool(group) for group in groups), "claims": len(groups)}


class PreparedRunner:
    def __init__(self, authorized, config, checkpoint, transport, ridge, backends, original, documents, fingerprints):
        self.authorized = dict(authorized)
        self.config, self.checkpoint, self.transport = config, checkpoint, transport
        self.ridge, self.backends, self.original, self.documents = ridge, backends, original, documents
        self.fingerprints = dict(fingerprints)
        if not all(self.fingerprints.get(key) for key in ("corpus", "index", "ridge", "original")):
            raise ValueError("Exact runtime fingerprints are required")

    def run(self, question: Question, system: str) -> dict:
        if (question.partition not in {"train", "validation"} or self.authorized.get(question.identifier) != question
                or system not in SYSTEMS):
            raise ValueError("Question or version outside the authorized plan")
        key = fingerprint([SCHEMA, asdict(question), system, asdict(self.config), self.fingerprints,
                           prompt_catalog(), self.transport.adapter_id])
        saved = self.checkpoint.job(key)
        if saved is not None:
            return {**saved, "job_checkpoint_reused": True, "provider_calls_this_invocation": 0}
        result = self._execute(question, system, key)
        self.checkpoint.save_job(key, result)
        return result

    def _assessment(self, key, round_, query, context, trace):
        prompt = ASSESS_TEXT + "\nQuery JSON: " + json_data(query) + "\nEvidence JSON array: " + context.payload
        reply, call = self.checkpoint.call(key, "assessment", round_, prompt, ASSESS_PROMPT,
                                           self.config.assessment, self.transport)
        trace.append(call)
        try:
            return replace(parse_assessment(reply.text, context), method_version=ASSESS_PROMPT)
        except (ValueError, TypeError):
            return assessment_error("structured", ASSESS_PROMPT, "invalid_assessment_output")

    def _generate(self, key, query, context, trace):
        controlled = AlwaysSufficient().assess(AssessmentInput(query, context, NO_CALLS))
        prompt = (GENERATE_TEXT + "\nQuery JSON: " + json_data(query)
                  + "\nAnswer policy JSON: " + json_data({"allow_partial": False})
                  + "\nEvidence JSON array: " + context.payload)
        reply, call = self.checkpoint.call(key, "generation", 0, prompt, GENERATE_PROMPT,
                                           self.config.generation, self.transport)
        trace.append(call)
        audit = citation_probe(reply.text, set(context.supplied_ids))
        try:
            parsed = parse_response(reply.text, GenerationInput(query, context, controlled, False))
            return replace(parsed, method_version=GENERATE_PROMPT), audit
        except (ValueError, TypeError):
            return generation_error("invalid_generation_output"), audit

    def _retrieve(self, question, system, key, timing, receipts, state):
        query = question.query
        cfg = self.config
        context = state["context"]
        if system == "original_retrieval_aware":
            if cfg.max_backend_calls < 4:
                raise ValueError("Original router requires a four-call worst-case budget")
            try:
                original = self.original.run(query)
            except OriginalExecutionFailure as error:
                state.update(operations=error.operations,
                             dense=sum(op["component"] == "dense" for op in error.operations),
                             bm25=sum(op["component"] == "bm25" for op in error.operations))
                timing["initial_retrieval_ns"] = sum(op["elapsed_ns"] for op in error.operations)
                raise
            for stage in ("router_inference_ns", "feature_extraction_ns"):
                timing[stage] = original["timings_ns"][stage]
            timing["initial_retrieval_ns"] = original["timings_ns"]["retrieval_ns"]
            state.update(initial=original["strategy"], operations=original["operations"],
                         dense=original["dense_calls"], bm25=original["bm25_calls"])
            retrieved = [Evidence(Strategy(original["strategy"]), tuple(
                Hit(self.documents[qid], None) for qid in original["ranked_chunk_ids"]))]
            with measure(timing, "packing_ns"):
                state["context"] = pack(cfg.packer, retrieved, cfg.context)
            state["contexts"].append(self._context_info(state["context"]))
            return
        router = FixedRouter(Strategy(system.removeprefix("fixed_"))) if system.startswith("fixed_") else self.ridge
        route = QueryRoutedRetrieval(router, self.backends).prepare(query)
        request, plan = route.request, route.plan
        state["initial"] = plan.strategy.value
        for stage in STAGES[:3]:
            timing[stage] = getattr(route.timings, stage)
        retrieved = []
        try:
            maximum = cfg.max_rounds if system in ESCALATE_SYSTEMS else 0
            for index in range(maximum + 1):
                if plan in state["plans"]:
                    state["stop"] = "duplicate_plan"
                    break
                counts = request.accounting()
                if counts.dense_calls + counts.bm25_calls + request.additional_calls(plan) > cfg.max_backend_calls:
                    state["stop"] = "backend_budget"
                    break
                if index and cfg.safe_saturation_stop and saturated_persistence(cfg.packer, context, cfg.context):
                    state["stop"] = "provably_saturated_preserved_context"
                    break
                phase = "escalation" if index else "initial"
                with measure(timing, phase + "_retrieval_ns"):
                    ranked = request.execute(plan, phase=phase)
                state["plans"].append(plan)
                retrieved.append(Evidence(ranked.strategy, tuple(Hit(hit.document, None) for hit in ranked.items)))
                with measure(timing, "packing_ns"):
                    updated = pack(cfg.packer, retrieved, cfg.context, context)
                repeat = index and context_signature(updated) == context_signature(context)
                context = updated
                state["context"] = context
                state["contexts"].append(self._context_info(context))
                if repeat:
                    state["stop"] = "identical_supplied_payload"
                    break
                if system not in ASSESS_SYSTEMS or not context.items:
                    break
                with measure(timing, "assessment_ns"):
                    assessed = self._assessment(key, index, query, context, receipts)
                state["assessments"].append(assessed)
                if assessed.state is AssessmentState.ERROR:
                    state["errors"].append(assessed.error_code)
                    break
                if assessed.state is AssessmentState.SUFFICIENT or system not in ESCALATE_SYSTEMS:
                    break
                if index == maximum or len(state["assessments"]) == cfg.max_assessments:
                    state["stop"] = "escalation_or_assessment_budget"
                    break
                choice = StudyLadder().next_action(request.planner, assessed, state["plans"])
                if choice is None:
                    break
                plan = choice.plan
        finally:
            counts = request.accounting()
            state.update(dense=counts.dense_calls, bm25=counts.bm25_calls, cache=counts.cache_reuses,
                         operations=[asdict(op) for op in counts.operations])

    def _execute(self, question, system, key):
        started = perf_counter_ns()
        timing = defaultdict(int)
        receipts = []
        state = {"context": pack(self.config.packer, [], self.config.context), "initial": None, "plans": [],
                 "operations": [], "assessments": [], "contexts": [], "errors": [], "stop": "policy_finished",
                 "dense": 0, "bm25": 0, "cache": 0}
        try:
            self._retrieve(question, system, key, timing, receipts, state)
        except CheckpointBlocked:
            raise
        except Exception as error:
            state["errors"].append("retrieval_or_packing_" + type(error).__name__)
        context = state["context"]
        last = state["assessments"][-1] if state["assessments"] else None
        strict_stop = system == "query_only_strict_abstention" and (
            last is None or last.state is not AssessmentState.SUFFICIENT or last.contradictory_ids)
        audit = None
        if not context.items or state["errors"] or strict_stop:
            response = abstain(state["errors"][0] if state["errors"] else "evidence_missing_or_not_sufficient", last)
        else:
            with measure(timing, "generation_ns"):
                response, audit = self._generate(key, question.query, context, receipts)
            if response.reason == "invalid_generation_output":
                state["errors"].append(response.reason)
        for name in STAGES:
            timing[name] += 0
        timing["total_ns"] = perf_counter_ns() - started
        return {"schema": SCHEMA, "job_fingerprint": key, "question_id": question.identifier,
                "question_version": question.version, "partition": question.partition, "system": system,
                "initial_strategy": state["initial"], "plans": [asdict(plan) for plan in state["plans"]],
                "supplied_contexts": state["contexts"], "supplied_ids": context.supplied_ids,
                "supplied_payload_sha256": context_signature(context), "response": asdict(response),
                "answer_text": response.answer_text, "candidate_citation_audit": audit,
                "assessment": [asdict(item) for item in state["assessments"]], "errors": state["errors"],
                "retrieval_stop": state["stop"], "timings_ns": dict(timing),
                "backend_calls": {name: state[name] for name in ("dense", "bm25")},
                "retrieval_operations": state["operations"], "retrieval_cache_hits": state["cache"],
                "provider_calls_this_invocation": sum(row["provider_calls_this_run"] for row in receipts),
                "provider_requests": receipts, "checkpoint_accounting": self.checkpoint.accounting(),
                "job_checkpoint_reused": False,
                "answer_judgment_key": fingerprint([key, context_signature(context), asdict(response)])}

    @staticmethod
    def _context_info(context):
        return {"payload_sha256": context_signature(context), "supplied_ids": context.supplied_ids,
                "characters": len(context.payload), "estimated_tokens": estimate_tokens(context.payload),
                "source_passages": [{"evidence_id": item.evidence_id, "text": item.text,
                                     "source": asdict(item.source)} for item in context.items]}
