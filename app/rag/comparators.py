"""Named research controls. Components are injected and no resources are loaded here."""

from dataclasses import replace
from enum import Enum

from app.adaptive.query_routing import FixedRouter, Router, Strategy
from app.generation.grounded import Generator
from app.rag.adaptive_pipeline import AdaptivePipeline, PipelineConfig
from app.rag.escalation import EvidenceGuidedEscalation, FixedHybridFallback, NoEscalation
from app.rag.query_routed import QueryRoutedRetrieval, RetrievalBackends
from app.rag.sufficiency import Assessor


class Comparator(str, Enum):
    FIXED_DENSE = "fixed_dense"
    FIXED_BM25 = "fixed_bm25"
    FIXED_HYBRID = "fixed_hybrid"
    HISTORICAL = "historical_adaptive"
    QUERY_ONLY = "query_only_no_escalation"
    FIXED_ESCALATION = "query_only_fixed_escalation"
    GUIDED = "query_only_evidence_guided"
    GUIDED_ABSTENTION = "query_only_evidence_guided_strict_abstention"


def make_comparator(
    name: Comparator, *, backends: RetrievalBackends, assessor: Assessor, generator: Generator,
    router: Router | None = None, config: PipelineConfig | None = None,
) -> AdaptivePipeline:
    if not isinstance(name, Comparator) or name is Comparator.HISTORICAL:
        raise ValueError("Use the preserved RAGPipeline directly for the historical comparator")
    fixed = {
        Comparator.FIXED_DENSE: Strategy.DENSE, Comparator.FIXED_BM25: Strategy.BM25,
        Comparator.FIXED_HYBRID: Strategy.HYBRID,
    }
    if name in fixed:
        router = FixedRouter(fixed[name])
    if router is None:
        raise ValueError("Query-only comparators require an explicit router")
    policy = NoEscalation()
    config = config if config is not None else PipelineConfig(allow_partial=name is Comparator.GUIDED)
    if name is Comparator.FIXED_ESCALATION:
        policy = FixedHybridFallback()
    elif name in {Comparator.GUIDED, Comparator.GUIDED_ABSTENTION}:
        policy = EvidenceGuidedEscalation()
    if name is Comparator.GUIDED_ABSTENTION:
        config = replace(config, allow_partial=False)
    return AdaptivePipeline(QueryRoutedRetrieval(router, backends), assessor, policy, generator, config)
