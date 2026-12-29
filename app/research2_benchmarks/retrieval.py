"""Training-only retrieval integration and Phase 1 budget contract."""

from dataclasses import dataclass
import json

from app.retrieval.bm25_retriever import BM25Retriever
from app.retrieval.dense_retriever import retrieve_with_scores
from app.retrieval.hybrid_retriever import HybridRetriever

from .datasets import Record, Unit

PROBE = ("bm25", 5)
FOLLOWUPS = {
    "S": (),
    "E": (("bm25", 15),),
    "C": (("dense", 10),),
    "H": (("bm25", 10), ("dense", 10)),
}
MAX_STARTS = 3
MAX_ROWS = 25
MAX_TOKENS = 512


def identifier(document):
    return document.metadata["chunk_id"]


@dataclass(frozen=True)
class Request:
    id: str
    query: str
    scope: str
    scope_id: str
    units: tuple[Unit, ...]


def training_request(row: Record, scope: str, corpus: tuple[Record, ...] = ()) -> Request:
    if row.partition != "train":
        raise ValueError("Phase 2 retrieval accepts training records only")
    if scope == "qasper-document" and row.dataset == "qasper" and row.source_document_id and not corpus:
        units, scope_id = row.units, row.source_document_id
    elif scope == "musique-supplied" and row.dataset == "musique-ans" and not corpus:
        units, scope_id = row.units, row.id
    elif scope == "qasper-corpus" and row.dataset == "qasper" and corpus and all(
        r.dataset == "qasper" and r.partition == "train" and r.source_document_id for r in corpus
    ):
        from .datasets import identity
        papers = {}
        for record in corpus:
            prior = papers.setdefault(record.source_document_id, record.units)
            if prior != record.units:
                raise ValueError("Contradictory document content in corpus")
        if papers.get(row.source_document_id) != row.units:
            raise ValueError("Corpus must contain the query document")
        units = tuple(unit for key in sorted(papers) for unit in papers[key])
        scope_id = identity(json.dumps(sorted((unit.id, identity(unit.text)) for unit in units)))
    else:
        raise ValueError("Dataset, partitions or scope are incompatible")
    if not units or len({u.id for u in units}) != len(units):
        raise ValueError("Scope requires nonempty, unique units")
    return Request(row.id, row.query, scope, scope_id, units)


class Engine:
    def __init__(self, request: Request, dense_factory):
        from langchain_core.documents import Document
        self.scope_key = (request.scope, request.scope_id)
        self.documents = tuple(Document(page_content=unit.text, metadata={
            "source": unit.document_id, "chunk_id": unit.id
        }) for unit in sorted(request.units, key=lambda unit: unit.id))
        self.dense_factory = dense_factory
        self.dense = None
        self.by_id = {identifier(doc): doc for doc in self.documents}
        self.bm25 = BM25Retriever(self.documents)
        self.hybrid = HybridRetriever(self.documents, None, rrf_k=60, bm25_retriever=self.bm25)

    def fetch(self, backend: str, query: str, depth: int):
        depth = min(depth, len(self.documents))
        if backend == "bm25":
            found = self.bm25.retrieve(query, k=depth)
            return tuple(result["document"] for result in found)
        if backend != "dense":
            raise ValueError("Unknown backend")
        if self.dense is None:
            self.dense = self.dense_factory(self.documents)
        found = retrieve_with_scores(self.dense, query, k=depth)
        return tuple(doc for doc, _ in sorted(found, key=lambda result: (result[1], identifier(result[0]))))

    def fuse(self, lexical, dense):
        found = self.hybrid.fuse(dense, [{"document": doc} for doc in lexical], k=len(lexical) + len(dense))
        return tuple(r["document"] for r in sorted(
            found, key=lambda r: (-r["score"], identifier(r["document"]))
        )[:20])


class Block:
    """One predeclared arrival block. Credits are consumed on attempted optional calls."""

    def __init__(self, size: int = 100):
        if not 1 <= size <= 100:
            raise ValueError("Use a complete or final partial block of 1 to 100 arrivals")
        self.size = size
        self.remaining = size // 2
        self.arrivals = 0

    def claim_arrival(self):
        if self.arrivals >= self.size:
            raise BudgetExceeded("Block has no remaining arrival slots")
        self.arrivals += 1


class BudgetExceeded(ValueError):
    pass


class QueryBudget:
    def __init__(self, block: Block):
        block.claim_arrival()
        self.block = block
        self.calls = []
        self.rows = 0

    def admit(self, calls, *, probe=False):
        if (len(self.calls) + len(calls) > MAX_STARTS
                or self.rows + sum(depth for _, depth in calls) > MAX_ROWS
                or (not probe and len(calls) > self.block.remaining)):
            raise BudgetExceeded("Plan exceeds the available budget")

    def run(self, call, execute, *, probe=False):
        if probe and (call != PROBE or self.calls):
            raise BudgetExceeded("The mandatory probe is the first backend call")
        if not probe and not self.calls:
            raise BudgetExceeded("Optional retrieval requires a probe")
        self.admit((call,), probe=probe)
        self.calls.append(call)
        if not probe:
            self.block.remaining -= 1
        found = tuple(execute(*call))
        if len(found) > call[1]:
            raise ValueError("Backend exceeded its reserved result depth")
        self.rows += len(found)
        return found


@dataclass(frozen=True)
class Result:
    action: str
    ranking: tuple[str, ...]
    packed_ids: tuple[str, ...]
    evidence: str
    packed_tokens: int
    calls: tuple[tuple[str, int], ...]
    rows: int
    error_stage: str | None


def pack(documents, count_tokens):
    """Pack indivisible units. Count the exact UTF-8 JSON string's model tokens."""
    def serialize(items):
        return json.dumps(items, ensure_ascii=False, separators=(",", ":"))

    items = []
    result = serialize(items)
    tokens = count_tokens(result)
    if tokens > MAX_TOKENS:
        raise BudgetExceeded("Empty evidence envelope exceeds token limit")
    for doc in documents:
        item = {"id": identifier(doc), "text": doc.page_content}
        candidate = serialize([*items, item])
        size = count_tokens(candidate)
        if size <= MAX_TOKENS:
            items.append(item)
            result, tokens = candidate, size
    return tuple(item["id"] for item in items), result, tokens


@dataclass(frozen=True)
class Probe:
    ranking: tuple
    failed: bool


class QueryExecution:
    """Single-request state. Use the probe once and finalize exactly one action."""

    def __init__(self, request: Request, engine: Engine, block: Block):
        if engine.scope_key != (request.scope, request.scope_id):
            raise ValueError("Engine scope differs from request scope")
        self.request, self.engine = request, engine
        self.budget = QueryBudget(block)
        self.probe = None
        self.finished = False

    def _fetch(self, backend, depth):
        return self.engine.fetch(backend, self.request.query, depth)

    def start(self) -> Probe:
        if self.probe is not None:
            raise ValueError("Probe has already been used")
        try:
            self.probe = Probe(self.budget.run(PROBE, self._fetch, probe=True), False)
        except Exception:
            self.probe = Probe((), True)
        return self.probe

    def feasible(self) -> tuple[str, ...]:
        if self.probe is None or self.finished:
            raise ValueError("Feasibility requires one open probe")
        if self.probe.failed:
            return ("S",)
        actions = []
        for action, plan in FOLLOWUPS.items():
            try:
                self.budget.admit(plan)
            except BudgetExceeded:
                continue
            actions.append(action)
        return tuple(actions)

    def finish(self, action, count_tokens) -> Result:
        if action not in self.feasible():
            raise BudgetExceeded(f"Action is outside the admitted set: {action}")
        self.finished = True
        plan = FOLLOWUPS[action]
        ranking = self.probe.ranking
        error = "probe" if self.probe.failed else None
        try:
            if action == "E":
                ranking = self.budget.run(plan[0], self._fetch)
            elif action == "C":
                dense = self.budget.run(plan[0], self._fetch)
                probe_ids = {identifier(doc) for doc in ranking}
                ranking += tuple(doc for doc in dense if identifier(doc) not in probe_ids)
            elif action == "H":
                lexical = self.budget.run(plan[0], self._fetch)
                dense = self.budget.run(plan[1], self._fetch)
                ranking = self.engine.fuse(lexical, dense)
        except Exception:
            error = "followup"
        ids, text, tokens = pack(ranking, count_tokens)
        return Result(action, tuple(map(identifier, ranking)), ids, text, tokens,
                      tuple(self.budget.calls), self.budget.rows, error)


def retrieve(request: Request, engine: Engine, action: str, block: Block, count_tokens) -> Result:
    if action not in FOLLOWUPS:
        raise ValueError(f"Unknown action: {action}")
    execution = QueryExecution(request, engine, block)
    probe = execution.start()
    return execution.finish("S" if probe.failed else action, count_tokens)
