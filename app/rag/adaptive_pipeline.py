"""Bounded orchestration of query-only routing, escalation and grounded generation."""

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from math import isfinite
from time import perf_counter_ns

from app.adaptive.query_routing import Strategy
from app.generation.grounded import (
    GenerationInput, Generator, GroundedResponse, ResponseStatus, generation_error, validate_response,
)
from app.generation.structured import ProviderCall, estimate_tokens
from app.rag.escalation import EscalationPolicy, EvidenceGuidedEscalation, FixedHybridFallback
from app.rag.evidence_context import ContextLimits, EvidenceContext, Exclusion, Provenance, build_context
from app.rag.query_routed import (
    Evidence, QueryRoutedRetrieval, RetrievalAccounting, RetrievalPlan, RoutedRequest, cutoff,
)
from app.rag.sufficiency import (
    Assessment, AssessmentInput, AssessmentState, Assessor, assessment_error, validate_assessment,
)
from app.research_config import RETRIEVAL_K

CONFIG_SCHEMA = "adaptive-rag-config-v1"
TRACE_SCHEMA = "adaptive-rag-trace-v1"


@dataclass(frozen=True)
class PipelineConfig:
    initial_k: int = RETRIEVAL_K
    max_escalation_rounds: int = 2
    max_backend_calls: int = 6
    max_assessments: int = 3
    max_elapsed_ms: float | None = None
    context: ContextLimits = ContextLimits()
    allow_partial: bool = False
    schema: str = CONFIG_SCHEMA

    def __post_init__(self) -> None:
        cutoff(self.initial_k)
        for limit in (self.max_escalation_rounds, self.max_backend_calls, self.max_assessments):
            if type(limit) is not int or limit < 0:
                raise ValueError("Round and call limits must be nonnegative integers")
        if self.max_elapsed_ms is not None and (
            type(self.max_elapsed_ms) not in (int, float) or not isfinite(self.max_elapsed_ms)
            or self.max_elapsed_ms <= 0
        ):
            raise ValueError("Elapsed budget must be a finite positive number of milliseconds")
        if (type(self.allow_partial) is not bool or not isinstance(self.context, ContextLimits)
                or self.schema != CONFIG_SCHEMA):
            raise ValueError("Invalid pipeline configuration")


@dataclass(frozen=True)
class ContextTrace:
    retrieved_ids: tuple[str, ...]
    supplied_ids: tuple[str, ...]
    supplied_sources: tuple[Provenance, ...]
    exclusions: tuple[Exclusion, ...]
    overlapping_pairs: tuple[tuple[str, str], ...]
    truncated: bool
    serialized_characters: int
    estimated_context_tokens: int

    @classmethod
    def from_context(cls, context: EvidenceContext) -> "ContextTrace":
        return cls(context.retrieved_ids, context.supplied_ids,
                   tuple(item.source for item in context.items), context.exclusions,
                   context.overlapping_pairs, context.truncated, len(context.payload),
                   estimate_tokens(context.payload))


@dataclass(frozen=True)
class EscalationEvent:
    plan: RetrievalPlan
    reason: str
    outcome: str


@dataclass(frozen=True)
class Timing:
    preprocessing_ns: int = 0
    feature_extraction_ns: int = 0
    router_inference_ns: int = 0
    retrieval_ns: int = 0
    context_ns: int = 0
    assessment_ns: int = 0
    escalation_ns: int = 0
    generation_ns: int = 0
    total_ns: int = 0


@dataclass(frozen=True)
class ExecutionTrace:
    config: PipelineConfig
    policy: str
    policy_options: dict[str, int]
    initial_strategy: Strategy | None
    initial_plan: RetrievalPlan | None
    initial_dense_calls: int
    initial_bm25_calls: int
    retrieval: RetrievalAccounting
    cache_hits: int
    cache_misses: int
    escalations: tuple[EscalationEvent, ...]
    contexts: tuple[ContextTrace, ...]
    assessments: tuple[Assessment, ...]
    assessment_calls: int
    assessment_provider_calls: int
    generation_calls: int
    generation_provider_calls: int
    generation_context_ids: tuple[str, ...]
    generation_provider: ProviderCall | None
    generation_method: str
    generation_version: str
    timing: Timing
    response_status: ResponseStatus
    termination_reason: str
    retrieval_stop_reason: str
    errors: tuple[str, ...]
    budget_exhausted: str | None
    schema: str = TRACE_SCHEMA

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class AdaptiveResult:
    response: GroundedResponse
    trace: ExecutionTrace


class ElapsedBudget(TimeoutError):
    pass


class _Execution:
    """Per-request state, including timings of disjoint stage invocations."""

    def __init__(self, config: PipelineConfig) -> None:
        self.config = config
        self.started = perf_counter_ns()
        self.timings: dict[str, int] = {}
        self.routed: RoutedRequest | None = None
        self.plans: list[RetrievalPlan] = []
        self.retrieved: list[Evidence] = []
        self.contexts: list[EvidenceContext] = []
        self.assessments: list[Assessment] = []
        self.assessed_context: EvidenceContext | None = None
        self.escalations: list[EscalationEvent] = []
        self.errors: list[str] = []
        self.generation_calls = 0
        self.generation_context_ids: tuple[str, ...] = ()
        self.budget: str | None = None

    @contextmanager
    def measure(self, stage: str):
        started = perf_counter_ns()
        try:
            yield
        finally:
            self.timings[stage] = self.timings.get(stage, 0) + perf_counter_ns() - started

    def check_time(self) -> None:
        limit = self.config.max_elapsed_ms
        if limit is not None and (perf_counter_ns() - self.started) / 1_000_000 >= limit:
            self.budget = "elapsed_time"
            raise ElapsedBudget("Elapsed budget exhausted")

    def accounting(self) -> RetrievalAccounting:
        if self.routed is None:
            return RetrievalAccounting(0, 0, 0, 0, 0, ())
        return self.routed.request.accounting()

    def permits(self, plan: RetrievalPlan) -> bool:
        assert self.routed is not None
        spent = self.accounting()
        required = self.routed.request.additional_calls(plan)
        return spent.dense_calls + spent.bm25_calls + required <= self.config.max_backend_calls

    def retrieve(self, plan: RetrievalPlan, *, initial: bool) -> None:
        assert self.routed is not None
        with self.measure("retrieval_ns"):
            result = self.routed.request.execute(plan, phase="initial" if initial else "escalation",
                                                 check_time=self.check_time)
        self.plans.append(plan)
        self.retrieved.append(result)
        self.check_time()

    def rebuild_context(self) -> EvidenceContext:
        with self.measure("context_ns"):
            context = build_context(self.retrieved, self.config.context)
        self.contexts.append(context)
        self.check_time()
        return context

    def finalize(self, response: GroundedResponse, policy: EscalationPolicy, stop: str) -> AdaptiveResult:
        accounting = self.accounting()
        initial = self.routed.plan if self.routed else None
        usage = response.provider_call
        context_traces = tuple(ContextTrace.from_context(context) for context in self.contexts)
        assessment_provider_calls = sum(item.provider_call.attempted for item in self.assessments
                                        if item.provider_call is not None)
        options = {}
        if isinstance(policy, FixedHybridFallback):
            options["fallback_k"] = policy.fallback_k
        if isinstance(policy, EvidenceGuidedEscalation):
            options["max_depth"] = policy.max_depth
        reason = response.reason or stop
        return AdaptiveResult(response, ExecutionTrace(
            self.config, type(policy).__name__, options, initial.strategy if initial else None, initial,
            accounting.dense_calls - accounting.escalation_dense_calls,
            accounting.bm25_calls - accounting.escalation_bm25_calls,
            accounting, accounting.cache_reuses, accounting.dense_calls + accounting.bm25_calls,
            tuple(self.escalations), context_traces, tuple(self.assessments), len(self.assessments),
            assessment_provider_calls, self.generation_calls, int(bool(usage and usage.attempted)),
            self.generation_context_ids, usage, response.method, response.method_version,
            Timing(**self.timings, total_ns=perf_counter_ns() - self.started),
            response.status, reason, stop, tuple(self.errors), self.budget,
        ))


def abstain(reason: str, assessment: Assessment | None = None,
            provider_call: ProviderCall | None = None) -> GroundedResponse:
    unresolved = () if assessment is None else tuple(dict.fromkeys(
        (*assessment.unresolved_requirements, *assessment.missing_information)))
    return GroundedResponse(ResponseStatus.ABSTAINED, reason=reason, unresolved=unresolved,
                            provider_call=provider_call)


class AdaptivePipeline:
    def __init__(
        self, retrieval: QueryRoutedRetrieval, assessor: Assessor, policy: EscalationPolicy,
        generator: Generator, config: PipelineConfig = PipelineConfig(),
    ) -> None:
        self.retrieval = retrieval
        self.assessor = assessor
        self.policy = policy
        self.generator = generator
        self.config = config

    def run(self, query: str) -> AdaptiveResult:
        execution = _Execution(self.config)
        try:
            stop = self._collect(query, execution)
        except ElapsedBudget:
            stop = "elapsed_time_budget"
        except Exception:
            execution.errors.append("context_or_execution_failure")
            stop = "execution_error"
        assessment = execution.assessments[-1] if execution.assessments else None
        response = self._respond(query, execution, stop, assessment)
        return execution.finalize(response, self.policy, stop)

    def _collect(self, query: str, stage: _Execution) -> str:
        stage.check_time()
        try:
            stage.routed = self.retrieval.prepare(query, k=self.config.initial_k)
        except Exception:
            stage.errors.append("query_or_routing_failure")
            return "routing_error"
        initial = stage.routed
        for name in ("preprocessing_ns", "feature_extraction_ns", "router_inference_ns"):
            stage.timings[name] = getattr(initial.timings, name)
        stage.check_time()
        if not stage.permits(initial.plan):
            stage.budget = "backend_calls"
            return "initial_retrieval_budget"
        try:
            stage.retrieve(initial.plan, initial=True)
        except ElapsedBudget:
            raise
        except Exception:
            stage.errors.append("initial_retrieval_failure")
            return "initial_retrieval_error"
        context = stage.rebuild_context()
        while True:
            if len(stage.assessments) >= self.config.max_assessments:
                stage.budget = "assessment_calls"
                return "assessment_budget"
            decision = self._assess(query, context, stage)
            if decision.state is AssessmentState.ERROR:
                return "assessment_error"
            if decision.state is AssessmentState.SUFFICIENT and context.items:
                return "sufficient_evidence"
            stop = self._escalate(decision, stage)
            if stop is not None:
                return stop
            expanded = stage.rebuild_context()
            if frozenset(expanded.supplied_ids) == frozenset(context.supplied_ids):
                return "unchanged_context"
            context = expanded

    def _assess(self, query: str, context: EvidenceContext, stage: _Execution) -> Assessment:
        stage.check_time()
        decision = None
        try:
            with stage.measure("assessment_ns"):
                decision = self.assessor.assess(AssessmentInput(query, context, stage.accounting()))
                decision = validate_assessment(decision, context)
        except Exception:
            usage = decision.provider_call if isinstance(decision, Assessment) else None
            if not isinstance(usage, ProviderCall):
                usage = None
            decision = assessment_error("pipeline", "v1", "assessor_contract_failure", usage)
        stage.assessments.append(decision)
        stage.assessed_context = context
        if decision.state is AssessmentState.ERROR:
            stage.errors.append(decision.error_code or "assessment_failure")
        stage.check_time()
        return decision

    def _escalate(self, assessment: Assessment, stage: _Execution) -> str | None:
        assert stage.routed is not None
        stage.check_time()
        with stage.measure("escalation_ns"):
            if len(stage.plans) - 1 >= self.config.max_escalation_rounds:
                stage.budget = "escalation_rounds"
                return "escalation_round_budget"
            choice = self.policy.next_action(stage.routed.request.planner, assessment, tuple(stage.plans))
            stage.check_time()
            if choice is None:
                return "policy_stopped"
            plan = choice.plan
            if plan in stage.plans:
                stage.escalations.append(EscalationEvent(plan, choice.reason, "repeated_plan"))
                return "repeated_plan"
            if len(stage.assessments) >= self.config.max_assessments:
                stage.budget = "assessment_calls"
                stage.escalations.append(EscalationEvent(plan, choice.reason, "assessment_budget"))
                return "assessment_budget"
            if not stage.permits(plan):
                stage.budget = "backend_calls"
                stage.escalations.append(EscalationEvent(plan, choice.reason, "retrieval_budget"))
                return "retrieval_budget"
        try:
            stage.retrieve(plan, initial=False)
        except ElapsedBudget:
            stage.escalations.append(EscalationEvent(plan, choice.reason, "elapsed_time_budget"))
            raise
        except Exception:
            stage.escalations.append(EscalationEvent(plan, choice.reason, "retrieval_error"))
            stage.errors.append("escalation_retrieval_failure")
            return "escalation_retrieval_error"
        stage.escalations.append(EscalationEvent(plan, choice.reason, "executed"))
        return None

    def _respond(
        self, query: str, stage: _Execution, stop: str, assessment: Assessment | None,
    ) -> GroundedResponse:
        if stop in {"routing_error", "execution_error", "assessment_error", "initial_retrieval_error",
                    "escalation_retrieval_error", "elapsed_time_budget", "initial_retrieval_budget"}:
            return abstain(stop, assessment)
        if not stage.contexts or not stage.contexts[-1].items:
            return abstain("empty_evidence", assessment)
        if assessment is None:
            return abstain(stop)
        if assessment.contradictory_ids:
            return abstain("contradictory_evidence", assessment)
        eligible = assessment.state is AssessmentState.SUFFICIENT or (
            assessment.state is AssessmentState.PARTIAL and self.config.allow_partial)
        if not eligible:
            reason = {
                AssessmentState.PARTIAL: "partial_answer_disabled",
                AssessmentState.UNCERTAIN: "uncertain_evidence",
                AssessmentState.INSUFFICIENT: "insufficient_evidence",
                AssessmentState.ERROR: "assessment_error",
            }
            return abstain(reason[assessment.state], assessment)
        # A no-op can reorder the evidence block. Use the exact last assessed context.
        context = stage.assessed_context
        assert context is not None
        request = GenerationInput(query, context, assessment, self.config.allow_partial)
        response = None
        try:
            stage.check_time()
            stage.generation_calls += 1
            stage.generation_context_ids = context.supplied_ids
            with stage.measure("generation_ns"):
                response = self.generator.generate(request)
                response = validate_response(response, request)
            if response.status is ResponseStatus.ERROR:
                stage.errors.append(response.reason or "generation_failure")
            stage.check_time()
        except ElapsedBudget:
            return abstain("elapsed_time_budget", assessment,
                            response.provider_call if isinstance(response, GroundedResponse) else None)
        except Exception:
            stage.errors.append("generator_contract_failure")
            usage = response.provider_call if isinstance(response, GroundedResponse) else None
            return generation_error("generator_contract_failure", usage if isinstance(usage, ProviderCall) else None)
        return response
