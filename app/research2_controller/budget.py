"""Policy-independent execution, admission and accounting for every method."""

from dataclasses import asdict, dataclass
from math import isfinite
from time import perf_counter_ns

from app.research2_benchmarks.retrieval import (
    FOLLOWUPS, MAX_ROWS, MAX_STARTS, MAX_TOKENS, PROBE, identifier, pack,
)

DIRECT = {"D": (("dense", 5),), "B": (PROBE,), "F": FOLLOWUPS["H"]}
CREDITS = {a: len(p) for a, p in FOLLOWUPS.items()} | {a: len(p) - 1 for a, p in DIRECT.items()}


@dataclass(frozen=True)
class BudgetView:
    size: int
    position: int
    extra_limit: int
    spent: int
    extras: int


@dataclass
class BlockBudget:
    size: int
    capacity: int
    remaining: int
    position: int = 0

    def __post_init__(self):
        if not (0 < self.size and self.size <= self.capacity
                and 0 <= self.position <= self.size
                and self.size - self.position <= self.remaining <= self.capacity - self.position):
            raise ValueError("Block capacity cannot fund its mandatory starts")

    @classmethod
    def begin(cls, size, planned_size, optional_quota):
        if (any(type(v) is not int for v in (size, planned_size, optional_quota))
                or not (1 <= size <= planned_size and optional_quota >= 0)):
            raise ValueError("Invalid block specification")
        return cls(size, size + (size * optional_quota // planned_size),
                   size + (size * optional_quota // planned_size))

    @property
    def extras(self):
        return self.remaining - (self.size - self.position)

    @property
    def extra_limit(self):
        return self.capacity - self.size

    @property
    def spent(self):
        return self.extra_limit - self.extras

    def view(self):
        return BudgetView(self.size, self.position, self.extra_limit, self.spent, self.extras)

    def open(self):
        if self.position >= self.size:
            raise ValueError("Workload block is closed")
        self.position += 1

    def permits(self, calls, already_started):
        future = self.size - self.position
        reserve_current = int(not already_started and not calls)
        return self.remaining - len(calls) >= future + reserve_current

    def debit(self):
        if self.remaining <= self.size - self.position:
            raise RuntimeError("Mandatory future block slots are reserved")
        self.remaining -= 1


@dataclass(frozen=True)
class Call:
    backend: str
    depth: int
    rows: int
    elapsed_ns: int
    ok: bool


@dataclass(frozen=True)
class Receipt:
    action: str
    ranked_ids: tuple[str, ...]
    packed_ids: tuple[str, ...]
    packed_tokens: int
    calls: tuple[Call, ...]
    probe_reuses: int
    elapsed_ns: int
    errors: tuple[str, ...]
    violations: tuple[str, ...]

    def trace(self):
        return asdict(self)


class Execution:
    """One arrival. The policy sees safe features and an action menu only."""

    def __init__(self, request, engine, block, count_tokens, *, direct=False):
        if engine.scope_key != (request.scope, request.scope_id):
            raise ValueError("Request outside attached engine scope")
        self.request, self.engine, self.block = request, engine, block
        self.count_tokens, self.direct = count_tokens, direct
        self.calls, self.errors, self.violations = [], [], []
        self.probe, self.probe_scores, self.finished = None, (), False
        self.started_ns = perf_counter_ns()
        self.block.open()

    def _admit(self, plan):
        return (len(self.calls) + len(plan) <= MAX_STARTS
                and sum(c.rows for c in self.calls) + sum(k for _, k in plan) <= MAX_ROWS
                and self.block.permits(plan, bool(self.calls)))

    def _call(self, backend, depth):
        if not self._admit(((backend, depth),)):
            raise RuntimeError("Unadmitted backend dispatch")
        self.block.debit()
        start = perf_counter_ns()
        rows, ok = 0, False
        try:
            if backend == "bm25":
                hits = self.engine.bm25.retrieve(self.request.query, k=depth)
                documents = tuple(hit["document"] for hit in hits)
                rows = len(documents)
                scores = tuple(float(hit["score"]) for hit in hits)
                if any(not isfinite(score) for score in scores):
                    raise ValueError("Invalid lexical scores")
            else:
                documents = self.engine.fetch(backend, self.request.query, depth)
                scores = ()
            rows = len(documents)
            ids = tuple(map(identifier, documents))
            if rows > depth:
                self.violations.append("backend_over_return")
            if len(set(ids)) != rows or not set(ids) <= self.engine.by_id.keys():
                self.violations.append("backend_invalid_membership")
            if self.violations:
                return None, ()
            ok = True
            return documents, scores
        except Exception as error:
            self.errors.append(f"{backend}:{type(error).__name__}")
            return None, ()
        finally:
            self.calls.append(Call(backend, depth, rows, perf_counter_ns() - start, ok))

    def start_probe(self):
        if self.direct or self.probe is not None or self.finished:
            raise ValueError("Probe may only start once in shared-probe mode")
        ranking, self.probe_scores = self._call(*PROBE)
        self.probe = ranking if ranking is not None else ()

    def admitted(self):
        if self.finished or (not self.direct and self.probe is None):
            raise ValueError("No active selection")
        if not self.direct and not self.calls[0].ok:
            return ("S",)
        menu = DIRECT if self.direct else FOLLOWUPS
        return tuple(a for a, plan in menu.items() if self._admit(plan))

    def finish(self, action):
        if action not in self.admitted():
            raise ValueError("Policy selected an unadmitted action")
        self.finished = True
        plan = (DIRECT if self.direct else FOLLOWUPS)[action]
        ranking = self.probe or ()
        reuse = int(not self.direct and action in {"S", "C"} and self.calls[0].ok)
        outputs = []
        for backend, depth in plan:
            documents, _ = self._call(backend, depth)
            if documents is None:
                reuse = int(not self.direct and self.calls[0].ok)
                break
            outputs.append(documents)
        else:
            if action in {"H", "F"}:
                ranking = self.engine.fuse(*outputs)
            elif action == "C":
                known = {identifier(doc) for doc in ranking}
                ranking = (*ranking, *(doc for doc in outputs[0] if identifier(doc) not in known))
            elif outputs:
                ranking = outputs[0]
        ids, _, count = pack(ranking, self.count_tokens)
        if (count > MAX_TOKENS or len(self.calls) > MAX_STARTS
                or sum(c.rows for c in self.calls) > MAX_ROWS):
            self.violations.append("hard_query_cap")
        return Receipt(action, tuple(map(identifier, ranking)), ids, count, tuple(self.calls), reuse,
                       perf_counter_ns() - self.started_ns, tuple(self.errors), tuple(self.violations))
