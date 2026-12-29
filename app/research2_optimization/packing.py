"""Whole-passage packers with a common exact serialized token limit."""

from dataclasses import dataclass
from itertools import combinations
from math import sqrt

from app.adaptive.query_features_v2 import COMMON_TERMS
from app.research2_development.collect import serialize
from app.retrieval.bm25_retriever import tokenize

PACKERS = ("rank", "diverse", "pairs")


@dataclass(frozen=True)
class Passage:
    id: str
    text: str


def vocabulary(text):
    return frozenset(w for w in tokenize(text) if len(w) > 2 and w not in COMMON_TERMS)


def pack(query, ranked, count, cap, mode):
    if mode not in PACKERS or len({p.id for p in ranked}) != len(ranked):
        raise ValueError("Unknown packer or duplicate ranked ID")
    payload = tuple({"id": p.id, "text": p.text} for p in ranked)
    known = {}

    def cost(selection):
        selection = tuple(sorted(selection))
        if selection not in known:
            known[selection] = count(serialize([payload[i] for i in selection]))
        return known[selection]

    if cost(()) > cap:
        raise ValueError("The empty payload does not fit")

    if mode == "rank":
        selected = ()
        for i in range(len(payload)):
            proposal = (*selected, i)
            if cost(proposal) <= cap:
                selected = proposal
    else:
        relevant = vocabulary(query)
        words = [vocabulary(p.text) for p in ranked]
        query_words = [w & relevant for w in words]
        sizes = [cost((i,)) for i in range(len(payload))]
        similarity = {}
        bridge = {}
        for a, b in combinations(range(len(payload)), 2):
            intersection = words[a] & words[b]
            similarity[a, b] = len(intersection) / max(1, len(words[a] | words[b]))
            bridge[a, b] = min(1.0, len(intersection - relevant) / 8)
        utilities = [(1 / sqrt(i + 1)) + .60 * len(v) / max(1, len(relevant))
                     for i, v in enumerate(query_words)]

        def pair_value(a, b, mode):
            pair = tuple(sorted((a, b)))
            novelty = .15 * bridge[pair] if mode == "pairs" else 0.0
            return novelty - .55 * similarity[pair]

        def utility(chosen, mode):
            covered = set().union(*(query_words[i] for i in chosen))
            value = sum(utilities[i] for i in chosen)
            total = sum(pair_value(a, b, mode) for a, b in combinations(chosen, 2))
            return value + 1.2 * len(covered) / max(1, len(relevant)) + total

        def grow(chosen):
            candidates = {i for i, n in enumerate(sizes) if n <= cap} - set(chosen)
            while candidates:
                current = utility(chosen, mode)
                best = sorted(candidates, key=lambda i: (
                    -(utility((*chosen, i), mode) - current) / sizes[i] ** .75, i
                ))
                admitted = False
                for i in best:
                    proposal = (*chosen, i)
                    if utility(proposal, mode) <= current or cost(proposal) > cap:
                        continue
                    chosen = proposal
                    candidates.remove(i)
                    admitted = True
                    break
                if not admitted:
                    break
            return chosen

        selected = grow(())
        if mode == "pairs":
            pairs = [pair for pair in combinations(range(min(8, len(payload))), 2)
                     if cost(pair) <= cap]
            if pairs:
                seed = max(pairs, key=lambda pair: (utility(pair, mode) / cost(pair) ** .5,
                                                    tuple(-i for i in pair)))
                challenger = grow(seed)
                selected = max((selected, challenger), key=lambda s: (utility(s, mode), -cost(s)))
    selected = tuple(sorted(selected))
    return tuple(ranked[i].id for i in selected), cost(selected), len(known)
