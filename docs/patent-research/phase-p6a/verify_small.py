"""Small independent witnesses only. No project imports, datasets or network."""

from fractions import Fraction
from itertools import permutations
import json
import math
import random


def public_index_c1c():
    bits = (1, 0, 1)
    angles = [math.pi / 6 + (i + 0.5) * math.pi / (6 * len(bits)) for i in range(len(bits))]
    delta = 1 - math.cos(angles[1] - angles[0])
    mean = 100
    length = 1 + 99 * 100000
    public_n = (len(bits) + 1) * (length - 1) // (mean - 1)
    private_n = 4 * public_n
    combined_n = public_n + private_n
    # All filler rows can have length 1. The private rows have length 100.
    assert (len(bits) + 1) * length + public_n - len(bits) - 1 == public_n * mean
    norm = 0.375 + 1.125 * length / mean

    def tf(feature):
        return round(feature * norm / (2.5 - feature))

    counts = []
    for z, angle in zip(bits, angles):
        radius = 1 if z else 1 - 0.75 * delta
        counts.append((tf(radius * math.cos(angle)), tf(radius * math.sin(angle)), 0))
    listed = (0, 0, tf(1))
    for doc in (*counts, listed):
        assert sum(doc) <= length

    def score(doc, factors):
        return sum(w * 2.5 * f / (f + norm) for w, f in zip(factors, doc))

    public_df = (len(bits), len(bits), 1)
    old = [math.log((public_n + 1) / (f + 0.5)) for f in public_df]
    listed_is_old_winner = score(listed, old) > max(score(t, old) for t in counts)
    decoded = []
    for angle in angles:
        target = (math.cos(angle), math.sin(angle), 1 - delta / 2)
        df = tuple(round((combined_n + 1) * math.exp(-w) - 0.5) for w in target)
        assert all(0 <= b - a <= private_n for a, b in zip(public_df, df))
        actual = [math.log((combined_n + 1) / (f + 0.5)) for f in df]
        decoded.append(int(max(score(t, actual) for t in counts) > score(listed, actual)))
    assert tuple(decoded) == bits
    return {"bits": bits, "decoded_public_only": decoded,
            "public_foreground_rows": len(bits) + 1, "total_public_rows": public_n,
            "supplied_listed_row_is_old_winner_in_tiny_fixture": listed_is_old_winner}


def ordering_and_repair():
    alpha, beta = Fraction(3, 8), Fraction(9, 8)
    # Matching row ID 1 has (tf,len)=(2,10); row ID 0 has (1,1).
    tie_at = Fraction(1, 24)
    left = 2 * (alpha + beta * tie_at)
    right = alpha + beta * 10 * tie_at
    assert left == right
    vertices = tuple(range(4))
    orders = [(0, *tail) for tail in permutations(vertices[1:])]
    adj = [set(zip(order, order[1:])) for order in orders]
    arcs = [(i, j) for i in vertices for j in vertices if i != j and j != 0]
    rng = random.Random(610)
    checks = 0
    multi = 0
    for _ in range(96):
        weights = {edge: rng.randrange(4) for edge in arcs}
        v = [rng.randrange(3) for _ in vertices]
        subset = {1, 2, 3}
        p = rng.randrange(3)
        reduced = {edge: w - v[edge[1]] - (p if set(edge) <= subset else 0)
                   for edge, w in weights.items()}
        u = [max([0, *(r for (s, _), r in reduced.items() if s == i)]) for i in vertices]
        ceiling = sum(v) + 2 * p + sum(u)
        short = {edge: u[edge[0]] - r for edge, r in reduced.items()}
        values = [sum(weights[e] for e in edges) for edges in adj]
        assert min(ceiling - f for f in values) >= 0
        reference = rng.randrange(len(orders))
        old = adj[reference]
        for i, k in old:
            lo_out = min([u[i], *(s for (a, b), s in short.items() if a == i and b != k)])
            lo_in = min([v[k], *(s for (a, b), s in short.items() if b == k and a != i)])
            assert all(lo_out + lo_in <= ceiling - val
                       for edges, val in zip(adj, values) if (i, k) not in edges)
        for eps in (0, 1, 2):
            cutoff = ceiling - values[reference] - eps
            forced = set()
            for i, k in old:
                lo_out = min([u[i], *(s for (a, b), s in short.items() if a == i and b != k)])
                lo_in = min([v[k], *(s for (a, b), s in short.items() if b == k and a != i)])
                if lo_out + lo_in >= cutoff:
                    forced.add((i, k))
            banned = {edge for edge in short if edge not in old and short[edge] >= cutoff}
            reduced_values = [val for edges, val in zip(adj, values)
                              if forced <= edges and not banned & edges]
            assert max(values) - max(reduced_values) <= eps
            multi += len(forced) > 1
            checks += 1
    return {"one_word_tie_mean": 24, "repair_checks": checks,
            "with_multiple_simultaneous_fixes": multi,
            "independent_fixes_counterexample": {"a_only": 10, "b_only": 10, "a_and_b": 8}}


def other_witnesses():
    start = 2 ** 52
    first_smt_products = [q * 0.3 for q in range(start + 1, start + 16)]
    assert len(set(first_smt_products)) == len(first_smt_products)
    assert math.ulp(first_smt_products[0]) == Fraction(1, 4)
    assert Fraction.from_float(0.3) > Fraction(1, 4)
    assert float(2 ** 53) == float(2 ** 53 + 1)
    nan = float("nan")
    assert (not (nan > 0)) and not nan <= 0

    # Source-equivalent re-encoding of the E-3 read path, not a C++ run.
    def patched(base, sidecar, lo, hi):
        bits = {r for r, v in enumerate(base) if lo <= v <= hi}
        if lo <= 0 <= hi:
            bits.difference_update(r for r, _ in sidecar)
        bits.update(r for r, v in sidecar if lo <= v <= hi)
        return sorted(bits)

    assert patched([0, 0], [(1, 300)], 0, 0) == [0]
    assert patched([0], [(0, 300), (0, 400)], 300, 300) == [0]
    assert patched([5], [(0, 300)], 5, 5) == [0]
    old = [20, 10]
    step = [30, 31]
    # P5-B2 first completes all writes to the baseline, then uses its final value
    # during a separate update loop. No equality check after lower_bound.
    final_baseline = [31, 10]
    sidecar = sorted(old)
    for new in step:
        victim = next((i for i, v in enumerate(sidecar) if v >= final_baseline[0]), None)
        if victim is not None:
            sidecar.pop(victim)
        sidecar.append(new)
        sidecar.sort()
    assert sidecar == [10, 20, 30, 31]
    return {"smt1_nearest_even_distinct": len(set(first_smt_products)),
            "smt1_binade_ulp": 0.25,
            "isolated_nan_obligation_unsat_by_semantics": True,
            "isolated_int_conversion_collision": True,
            "e1_expected_sorted": [10, 31], "e1_timed_loop_sorted": sidecar,
            "e3_duplicate_old_range_false_hit": True, "e3_unmasked_base_false_hit": True,
            "signed_bound_endpoint_arithmetic": {"min_minus_one": -2147483649,
                                                "max_plus_one": 2147483648},
            "correlated_survival_example": {"m": 100, "mean_flips": 1,
                                            "shared_event_survival": 0.99,
                                            "independent_poisson_limit": math.exp(-1)}}


if __name__ == "__main__":
    print(json.dumps({"c1c_tiny": public_index_c1c(), "repair": ordering_and_repair(),
                      "other": other_witnesses()}, indent=2))
