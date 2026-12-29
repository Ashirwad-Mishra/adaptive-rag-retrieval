import unittest

import numpy as np

from app.research2_benchmarks.datasets import Unit
from app.research2_benchmarks.retrieval import Engine, Request, identifier
from app.research2_benchmarks.test_integration import FakeDense
from app.research2_controller.budget import BlockBudget, DIRECT, FOLLOWUPS
from app.research2_controller.policy import FEATURES, Policy, Settings, initialize
from app.research2_development.collect import evidence_metrics

from .allocation import gain_choice
from .gate import Admission, SparseUse, plan
from .packing import PACKERS, Passage, pack


def scope():
    units = tuple(Unit(f"u{i:02}", "p", f"alpha shared group {i%3}") for i in range(30))
    return Request("q", "alpha", "qasper-document", "p", units)


class MechanismTests(unittest.TestCase):
    def test_all_packers_budget_and_whole_units(self):
        units = (Passage("a", "alpha beta"), Passage("b", "a" * 120),
                 Passage("c", "gamma extra text"), Passage("d", "alpha gamma"))
        for mode in PACKERS:
            ids, tokens, _ = pack("alpha gamma", units, len, 72, mode)
            self.assertLessEqual(tokens, 72)
            self.assertNotIn("b", ids)
            self.assertEqual(tuple(sorted(ids)), ids)
            self.assertEqual(evidence_metrics(tuple(p.id for p in units), ids, (frozenset("bc"),))["complete"], 0)
            self.assertEqual(pack("alpha gamma", units, len, 72, mode)[0], ids)

    def test_empty_and_duplicates(self):
        self.assertEqual(pack("alpha", (), len, 2, "pairs"), ((), 2, 1))
        with self.assertRaises(ValueError):
            pack("alpha", (), len, 1, "rank")
        with self.assertRaises(ValueError):
            pack("alpha", (Passage("a", "x"), Passage("a", "y")), len, 60, "diverse")

    def test_exact_sparse_prefix_including_ties(self):
        req = scope()
        engine = Engine(req, FakeDense)
        for action in ("E", "H"):
            old = SparseUse(engine, req.query, False)
            new = SparseUse(engine, req.query, True)
            for raw, cached in zip(plan(action, False), plan(action, True), strict=True):
                self.assertEqual(tuple(map(identifier, old(raw))), tuple(map(identifier, new(cached))))
        with self.assertRaises(ValueError):
            SparseUse(engine, req.query, True)(plan("E", True)[1])

    def test_reuse_charges_rows_and_protects_future_probe(self):
        block = BlockBudget.begin(2, 100, 0)
        ledger = Admission(block)
        self.assertFalse(ledger.permits(plan("E", False)))
        self.assertTrue(ledger.permits(plan("E", True)))
        for step in plan("E", True):
            ledger.dispatch(step)
            ledger.returned(step, step.depth)
        self.assertEqual((ledger.starts, ledger.rows, ledger.views, block.remaining), (1, 20, 1, 1))
        later = Admission(block)
        self.assertTrue(later.permits(plan("S", True)))
        self.assertFalse(later.permits(plan("H", True)))
        with self.assertRaises(ValueError):
            later.returned(plan("S", True)[0], 6)

    def test_tighter_schedule_preserves_global_gate_and_dense_call(self):
        ledger = Admission(BlockBudget.begin(48, 100, 50), allowance=1)
        self.assertFalse(ledger.permits(plan("H", False)))
        self.assertTrue(ledger.permits(plan("H", True)))
        self.assertFalse(plan("H", True)[-1].reuse)
        for a in DIRECT:
            self.assertFalse(any(x.reuse for x in plan(a, True)))

    def test_gain_uses_only_feasible_actions(self):
        initial = initialize([], tuple(FOLLOWUPS), len(FEATURES))
        policy = Policy(Settings("linucb"), initial)
        x = np.ones(len(FEATURES))
        block = BlockBudget.begin(48, 100, 50)
        block.open()
        optional = {a: plan(a, False)[1:] for a in FOLLOWUPS}
        self.assertEqual(gain_choice(policy, x, ("S",), optional, block.view(),
                                     {"bm25": .3, "dense": 1.}, .01).action, "S")


if __name__ == "__main__":
    unittest.main()
