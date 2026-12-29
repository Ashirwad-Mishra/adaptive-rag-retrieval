"""Deterministic workload, simulated feedback and evaluator-only grades."""

from dataclasses import dataclass, asdict
from fractions import Fraction
from hashlib import sha256
from heapq import heappop, heappush
from math import isfinite

from .policy import Event


def key(*parts):
    payload = bytearray()
    for part in ("research2-controller-v1", *parts):
        item = str(part).encode("utf-8")
        payload.extend(len(item).to_bytes(4, "big"))
        payload.extend(item)
    return int.from_bytes(sha256(payload).digest()[:8], "big")


def draw(*parts):
    return (key(*parts) >> 11) / 2**53


def workload(items, scenario, seed):
    """Items are (opaque ID, label-free high-demand membership)."""
    if scenario not in {"stationary", "abrupt", "gradual", "cost", "combined"}:
        raise ValueError("Unknown workload")
    if not items or len(set(i for i, _ in items)) != len(items):
        raise ValueError("Stream requires unique IDs")
    if scenario in {"stationary", "cost"}:
        return tuple(i for i, _ in sorted(items, key=lambda x: (key(seed, "stationary", x[0]), x[0])))
    queues = {flag: iter(sorted((i for i, high in items if high == flag),
                               key=lambda i: (key(seed, scenario, "stratum", i), i)))
              for flag in (False, True)}
    n = len(items)
    if sum(high for _, high in items) * 2 != n:
        raise ValueError("Shift scenarios require a balanced unique pool")
    cumulative = Fraction(0)
    ordered = []
    for t in range(n):
        p = (Fraction(1, 5) + Fraction(3, 5) * Fraction(2*t+1, 2*n) if scenario == "gradual"
             else Fraction(1 if t < n//2 else 4, 5))
        high = int(cumulative + p) > int(cumulative)
        ordered.append(next(queues[high]))
        cumulative += p
    return tuple(ordered)


def simulated_service(backend, time, total, scenario):
    shift = (scenario == "cost" and total//3 < time <= 2*total//3
             or scenario == "combined" and time > total//2)
    return (2.0 if shift else 1.0) if backend == "dense" else 0.3


@dataclass(frozen=True)
class FeedbackConfig:
    minimum_delay: int = 0
    maximum_delay: int = 0
    audit_probability: float = 1.0
    noise_probability: float = 0.0

    def __post_init__(self):
        if (not 0 <= self.minimum_delay <= self.maximum_delay or
                not all(0 <= p <= 1 for p in (self.audit_probability, self.noise_probability))):
            raise ValueError("Invalid feedback configuration")


class FeedbackQueue:
    def __init__(self):
        self.pending = []
        self.issued = set()

    def enqueue(self, *, origin, action, item, grade, cfg, seed):
        if origin in self.issued:
            raise ValueError("One receipt per executed arrival")
        self.issued.add(origin)
        if grade is None:
            return "unlabelled", None
        if draw(seed, "audit", item) >= cfg.audit_probability:
            return "missing", None
        width = cfg.maximum_delay - cfg.minimum_delay + 1
        due = origin + 1 + cfg.minimum_delay + key(seed, "delay", item) % width
        noisy = draw(seed, "noise", item) < cfg.noise_probability
        event = Event(origin, due, action, 1-grade if noisy else grade)
        heappush(self.pending, (due, origin, event))
        return ("scheduled-noisy" if noisy else "scheduled"), due

    def deliver(self, time):
        while self.pending and self.pending[0][0] <= time:
            yield heappop(self.pending)[2]

    def snapshot(self):
        return dict(issued=sorted(self.issued), pending=[asdict(event) for _, _, event in sorted(self.pending)])

    def restore(self, state):
        self.issued = set(state["issued"])
        self.pending = []
        for row in state["pending"]:
            event = Event(**row)
            heappush(self.pending, (event.due, event.origin, event))


@dataclass(frozen=True)
class Reward:
    complete: float = 1.0
    new_evidence: float = 0.0
    extra_cost: float = 0.0

    def __post_init__(self):
        if (not all(isfinite(v) and v >= 0 for v in (self.complete, self.new_evidence, self.extra_cost))
                or self.complete + self.new_evidence <= 0):
            raise ValueError("Reward needs a nonnegative evidence component")


def evaluate(groups, ranking, packed, probe_ids, extra_starts, reward):
    """Use gold only after execution. No hypothetical action outputs are accepted."""
    if not groups:
        return dict(complete=None, partial=None, new_evidence=None, rr5=None, reward=None)
    packed = frozenset(packed)
    novel = packed - frozenset(probe_ids)
    complete = int(any(group <= packed for group in groups))
    partial = max(len(group & packed) / len(group) for group in groups)
    new = max(len(group & novel) / len(group) for group in groups)
    gold = frozenset().union(*groups)
    mrr = next((1/rank for rank, unit in enumerate(ranking[:5], 1) if unit in gold), 0.0)
    value = (reward.complete * complete + reward.new_evidence * new
             - reward.extra_cost * extra_starts) / (reward.complete + reward.new_evidence)
    return dict(complete=complete, partial=partial, new_evidence=new, rr5=mrr,
                reward=max(0.0, min(1.0, value)))
