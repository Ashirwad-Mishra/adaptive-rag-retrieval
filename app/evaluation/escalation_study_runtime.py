"""Instrument the existing adaptive runtime without invoking generation."""

from dataclasses import asdict, dataclass
from time import perf_counter_ns

from app.adaptive.query_routing import Strategy
from app.generation.structured import estimate_tokens
from app.rag.adaptive_pipeline import AdaptivePipeline, abstain
from app.rag.escalation import EscalationChoice
from app.rag.query_routed import RetrievalBackends
from app.rag.sufficiency import AssessmentState


@dataclass(frozen=True)
class StudyLadder:
    lexical_gate: bool = False

    def next_action(self, planner, assessment, previous):
        if len(previous) >= 3 or assessment.state in {AssessmentState.ERROR, AssessmentState.SUFFICIENT}:
            return None
        if self.lexical_gate and assessment.state is AssessmentState.UNCERTAIN and len(previous) >= 2:
            return None
        if len(previous) == 1:
            initial = previous[0].strategy
            complement = {Strategy.BM25: Strategy.DENSE, Strategy.DENSE: Strategy.BM25,
                          Strategy.HYBRID: Strategy.HYBRID}[initial]
            plan = planner.plan(complement, k=10)
        else:
            plan = planner.plan(Strategy.HYBRID, k=20, hybrid_depths=(20, 20))
        return EscalationChoice(plan, ("lexical:" + assessment.state.value) if self.lexical_gate else "unconditional")


class BlockedGenerator:
    def generate(self, request):
        raise AssertionError("Generation is disabled in the retrieval-only experiment")


class RetrievalOnlyPipeline(AdaptivePipeline):
    """Keep runtime assessment, cache and budgets. Replace only the final response boundary."""

    def run_observed(self, query: str, recorder):
        self.assessment_walls = []
        self.escalation_walls = []
        result = self.run(query)
        trace = result.trace
        if trace.generation_calls or trace.generation_provider_calls or trace.assessment_provider_calls:
            raise RuntimeError("Unexpected generation or external assessment")
        plans, retrieved, contexts = self.snapshot
        if len(plans) != len(retrieved) or len(retrieved) != len(contexts):
            raise RuntimeError("Runtime stages did not produce auditable snapshots")
        return {"trace": trace.as_dict(), "rounds": summarize_rounds(plans, retrieved, contexts, recorder, trace),
                "assessment_wall_ns_by_attempt": self.assessment_walls,
                "escalation_wall_ns_by_attempt": self.escalation_walls}

    def _assess(self, query, context, stage):
        start = perf_counter_ns()
        try:
            return super()._assess(query, context, stage)
        finally:
            self.assessment_walls.append(perf_counter_ns() - start)

    def _escalate(self, assessment, stage):
        start = perf_counter_ns()
        try:
            return super()._escalate(assessment, stage)
        finally:
            self.escalation_walls.append(perf_counter_ns() - start)

    def _respond(self, query, stage, stop, assessment):
        self.snapshot = (tuple(stage.plans), tuple(stage.retrieved), tuple(stage.contexts))
        return abstain("generation_disabled_for_study", assessment)


class BackendRecorder:
    """Store actual candidate membership, including the two inputs to RRF."""

    def __init__(self, backends):
        self.source = backends
        self.candidates = {}

    def dense(self, query, *, k):
        documents = self.source.dense(query, k=k)
        self.candidates["dense", k] = [document.metadata["chunk_id"] for document in documents]
        return documents

    def bm25(self, query, *, k):
        results = self.source.bm25(query, k=k)
        self.candidates["bm25", k] = [hit["document"].metadata["chunk_id"] for hit in results]
        return results

    def backends(self):
        return RetrievalBackends(self.dense, self.bm25, self.source.fuse,
                                 self.source.dense_candidate_k, self.source.bm25_candidate_k)


def span(document):
    meta = document.metadata
    return {name: meta[name] for name in ("chunk_id", "document_id", "page_number", "start", "end")}


def context_span(item):
    return {"chunk_id": item.source.chunk_id, "document_id": item.source.document_id,
            "page_number": item.source.page, "start": item.source.start, "end": item.source.end,
            "evidence_id": item.evidence_id, "retrieval_round": item.retrieval_round}


def summarize_rounds(plans, retrieved, contexts, recorder, trace) -> list[dict]:
    operations = iter(trace.retrieval.operations)
    result = []
    for index, (plan, raw, context) in enumerate(zip(plans, retrieved, contexts, strict=True)):
        components = [(name, depth) for name, depth in (("dense", plan.dense_k), ("bm25", plan.bm25_k))
                      if depth is not None]
        cursors = [next(operations) for _ in range(len(components) + int(plan.strategy is Strategy.HYBRID))]
        expected = [*components, *((("fusion", plan.cutoff),) if plan.strategy is Strategy.HYBRID else ())]
        if [(op.component, op.cutoff) for op in cursors] != expected:
            raise ValueError("Executed calls do not match the recorded retrieval plan")
        rankings = [span(hit.document) for hit in raw.items]
        supplied = [context_span(item) for item in context.items]
        candidates = {name: recorder.candidates[name, depth] for name, depth in components}
        result.append({"round": index, "plan": asdict(plan), "ranked": rankings,
                       "supplied": supplied, "backend_candidate_ids": candidates,
                       "wall_operation_ns_nested": sum(op.elapsed_ns for op in cursors),
                       "new_backend_calls": sum(op.component != "fusion" and not op.cache_reused for op in cursors),
                       "cache_hits": sum(op.cache_reused for op in cursors),
                       "operations": [asdict(op) for op in cursors],
                       "context_characters": len(context.payload),
                       "estimated_context_tokens": estimate_tokens(context.payload),
                       "packing_exclusions": [asdict(exclusion) for exclusion in context.exclusions],
                       "context_truncated": context.truncated})
    if next(operations, None) is not None and not trace.errors:
        raise ValueError("Unassigned retrieval operations")
    return result
