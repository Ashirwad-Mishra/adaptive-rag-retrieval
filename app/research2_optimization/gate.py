"""Plan admission and request-local sparse ranking reuse."""

from dataclasses import dataclass
from math import isfinite

from app.research2_development.collect import CALLS, PLANS
from app.research2_controller.budget import MAX_ROWS, MAX_STARTS
from app.retrieval.bm25_retriever import tokenize


@dataclass(frozen=True)
class Step:
    index: int
    reuse: bool = False

    @property
    def backend(self):
        return CALLS[self.index][0]

    @property
    def depth(self):
        return CALLS[self.index][1]


def plan(action, reuse):
    return tuple(Step(i, reuse and action in {"E", "H"} and i in {1, 2}) for i in PLANS[action])


class Admission:
    """Budget is mutable only in this execution object, never in the learner."""

    def __init__(self, block, allowance=None):
        self.block = block
        self.allowance = allowance
        self.starts = 0
        self.rows = 0
        self.views = 0
        self.block.open()

    def permits(self, steps):
        bill = sum(not s.reuse for s in steps)
        remaining = self.block.size - self.block.position
        optional = max(0, self.starts + bill - 1)
        return (self.starts + bill <= MAX_STARTS
                and self.rows + sum(s.depth for s in steps) <= MAX_ROWS
                and self.block.remaining - bill >= remaining
                and (self.starts or bill > 0)
                and (self.allowance is None or optional <= self.allowance))

    def dispatch(self, step):
        if not self.permits((step,)):
            raise ValueError("Step violates protected resource envelope")
        if step.reuse:
            if not self.starts:
                raise ValueError("No originating backend launch")
            self.views += 1
        else:
            self.block.debit()
            self.starts += 1

    def returned(self, step, n):
        if not 0 <= n <= step.depth or self.rows + n > MAX_ROWS:
            raise ValueError("Backend exceeded candidate limit")
        self.rows += n


class SparseUse:
    """Private to one query and one immutable BM25 engine."""

    def __init__(self, engine, query, enabled):
        self.engine, self.query, self.enabled = engine, query, enabled
        self.ordered = None

    def __call__(self, step):
        if step.backend == "dense":
            if step.reuse:
                raise ValueError("Dense ranks cannot be reused")
            return self.engine.fetch("dense", self.query, step.depth)
        bm = self.engine.bm25
        if not self.enabled or (not step.reuse and step.index != 0):
            return tuple(x["document"] for x in bm.retrieve(self.query, k=step.depth))
        if step.reuse:
            if self.ordered is None:
                raise ValueError("No sparse scoring state for this request")
        else:
            if self.ordered is not None:
                raise ValueError("Sparse state cannot cross request starts")
            scores = bm.bm25.get_scores(tokenize(self.query))
            if not all(isfinite(score) for score in scores):
                raise ValueError("Non-finite sparse scores")
            self.ordered = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return tuple(bm.documents[i] for i in self.ordered[:step.depth])
