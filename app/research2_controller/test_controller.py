import dataclasses
from pathlib import Path
import sqlite3
import tempfile
import unittest

import numpy as np

from app.research2_benchmarks.datasets import Provenance, Record, Reference, Unit
from app.research2_benchmarks.retrieval import Engine, training_request
from app.research2_benchmarks.test_integration import FakeDense

from .budget import BlockBudget, DIRECT, Execution, FOLLOWUPS
from .policy import (Decision, Event, Example, FEATURES, QUERY_FEATURES, Policy, Settings,
                     initialize)
from .run import Checkpoint, run
from .simulation import FeedbackConfig, FeedbackQueue, Reward, evaluate, simulated_service, workload


def sample_rows(n=8):
    return {f"q{i}": Record(
        f"q{i}", "qasper", "train", f"What is alpha {i}?",
        tuple(Unit(f"p{i}:{j}", f"p{i}", f"alpha paragraph {j}") for j in range(25)),
        (Reference("a", "boolean", ("yes",), (f"p{i}:0",)),),
        Provenance("source", "train", f"q{i}"), f"p{i}"
    ) for i in range(n)}


def empty(shared=True):
    actions = tuple(FOLLOWUPS if shared else DIRECT)
    return initialize([], actions, len(FEATURES if shared else QUERY_FEATURES))


class ControllerTests(unittest.TestCase):
    def test_all_plans_and_budget_receipts(self):
        request = training_request(sample_rows(1)["q0"], "qasper-document")
        for action, (starts, rows) in {"S": (1, 5), "E": (2, 20), "C": (2, 15), "H": (3, 25)}.items():
            exe = Execution(request, Engine(request, FakeDense), BlockBudget.begin(5, 5, 2), len)
            exe.start_probe()
            result = exe.finish(action)
            self.assertEqual((len(result.calls), sum(c.rows for c in result.calls)), (starts, rows))
            self.assertLessEqual(result.packed_tokens, 512)
            self.assertFalse(result.violations)
            with self.assertRaises(ValueError):
                exe.finish("S")

    def test_future_probe_reservation(self):
        request = training_request(sample_rows(1)["q0"], "qasper-document")
        block = BlockBudget.begin(4, 4, 2)
        exe = Execution(request, Engine(request, FakeDense), block, len)
        exe.start_probe()
        exe.finish("H")
        self.assertEqual(block.remaining, 3)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            block.view().extras = 3
        with self.assertRaises(ValueError):
            BlockBudget.begin(4, 4, 1.5)
        for _ in range(3):
            exe = Execution(request, Engine(request, FakeDense), block, len)
            exe.start_probe()
            self.assertEqual(exe.admitted(), ("S",))
            with self.assertRaises(ValueError):
                exe.finish("E")
            exe.finish("S")
        self.assertEqual(block.remaining, 0)

    def test_direct_hybrid_schedule_and_no_probe_for_dense(self):
        policy = Policy(Settings("fixed-hybrid"), empty(False))
        request = training_request(sample_rows(1)["q0"], "qasper-document")
        block = BlockBudget.begin(4, 4, 2)
        choices = []
        for _ in range(4):
            exe = Execution(request, Engine(request, FakeDense), block, len, direct=True)
            choice = policy.choose(np.ones(len(QUERY_FEATURES)), exe.admitted(), block.view(), {}, uniform=0).action
            choices.append(choice)
            receipt = exe.finish(choice)
            self.assertEqual(len(receipt.calls), 2 if choice == "F" else 1)
        self.assertEqual(choices, ["B", "F", "B", "F"])
        exe = Execution(request, Engine(request, FakeDense), BlockBudget.begin(1, 1, 0), len, direct=True)
        self.assertEqual([c.backend for c in exe.finish("D").calls], ["dense"])

    def test_over_return_visible_and_failed_call_counted(self):
        request = training_request(sample_rows(1)["q0"], "qasper-document")
        engine = Engine(request, FakeDense)
        original = engine.bm25.retrieve
        engine.bm25.retrieve = lambda q, k: original(q, k+1)
        exe = Execution(request, engine, BlockBudget.begin(2, 2, 1), len)
        exe.start_probe()
        receipt = exe.finish("S")
        self.assertEqual(receipt.calls[0].rows, 6)
        self.assertFalse(receipt.calls[0].ok)
        self.assertIn("backend_over_return", receipt.violations)
        self.assertFalse(receipt.packed_ids)

    def test_feedback_timing_out_of_order_and_noise(self):
        q = FeedbackQueue()
        q.enqueue(origin=1, action="H", item="a", grade=1,
                  cfg=FeedbackConfig(4, 4, 1, 0), seed=2)
        q.enqueue(origin=2, action="S", item="b", grade=1,
                  cfg=FeedbackConfig(0, 0, 1, 1), seed=2)
        self.assertEqual(list(q.deliver(2)), [])
        event, = q.deliver(3)
        self.assertEqual((event.origin, event.grade), (2, 0))
        self.assertEqual(list(q.deliver(5)), [])
        self.assertEqual([e.origin for e in q.deliver(6)], [1])
        q2 = FeedbackQueue()
        status, due = q2.enqueue(origin=1, action="S", item="a", grade=1,
                                 cfg=FeedbackConfig(0, 0, 0), seed=2)
        self.assertEqual((status, due), ("missing", None))
        with self.assertRaises(ValueError):
            q2.enqueue(origin=1, action="S", item="a", grade=1, cfg=FeedbackConfig(), seed=2)

    def test_discount_age_and_forged_or_duplicate_event(self):
        model = Policy(Settings("discounted-linucb", gamma=0.5), empty())
        x = tuple(float(i == 0) for i in range(len(FEATURES)))
        decision = Decision(1, "H", x)
        event = Event(1, 4, "H", 1.0)
        for t in (1, 2, 3):
            model.advance(t)
        with self.assertRaises(ValueError):
            model.update(event, decision)
        model.advance(4)
        with self.assertRaises(ValueError):
            model.update(Event(1, 4, "C", 1.0), decision)
        self.assertTrue(model.update(event, decision))
        self.assertFalse(model.update(event, decision))
        self.assertEqual(model.matrices["H"][0, 0], 0.25)
        model.advance(5)
        self.assertEqual(model.vectors["H"][0], 0.125)
        np.testing.assert_array_equal(model.vectors["C"], 0)

    def test_frozen_no_updates_and_training_initialization(self):
        model = Policy(Settings("frozen"), empty())
        model.advance(1)
        model.advance(2)
        x = tuple(float(i == 0) for i in range(len(FEATURES)))
        self.assertFalse(model.update(Event(1, 2, "C", 1), Decision(1, "C", x)))
        self.assertEqual(model.updated, set())
        init = initialize([Example("train", "C", x, 1.0)], tuple(FOLLOWUPS), len(FEATURES))
        self.assertGreater(init.weights["C"][0], init.weights["S"][0])
        self.assertEqual(init.transform(x)[0], 1)
        with self.assertRaises(ValueError):
            initialize([Example("test", "C", x, 1.0)], tuple(FOLLOWUPS), len(FEATURES))

    def test_stream_order_and_cost_shift(self):
        items = [(f"q{i}", i%2 == 0) for i in range(100)]
        for kind in ("stationary", "abrupt", "gradual", "cost", "combined"):
            first = workload(items, kind, 4)
            self.assertEqual(first, workload(list(reversed(items)), kind, 4))
            self.assertEqual(set(first), {i for i, _ in items})
            if kind == "abrupt":
                self.assertEqual(sum(dict(items)[i] for i in first[:50]), 10)
        self.assertEqual(workload(items, "stationary", 4), workload(items, "cost", 4))
        self.assertEqual(simulated_service("dense", 41, 100, "cost"), 2)
        self.assertEqual(simulated_service("bm25", 41, 100, "cost"), 0.3)

    def test_reward_keeps_group_alternatives_and_no_hypothetical_stop_grade(self):
        groups = (frozenset(("a", "b")), frozenset(("c",)))
        grade = evaluate(groups, ("c",), ("c",), ("a",), 1, Reward(1, 0.5, 0.2))
        self.assertEqual((grade["complete"], grade["new_evidence"]), (1, 1))
        self.assertAlmostEqual(grade["reward"], 1.3/1.5)
        self.assertIsNone(evaluate((), (), (), (), 0, Reward())["reward"])

    def test_ambiguous_checkpoint_dispatch_fails_closed(self):
        with sqlite3.connect(":memory:") as db:
            journal = Checkpoint(db, {"profile": "test"})
            journal.claim(1)
            with self.assertRaises(RuntimeError):
                journal.latest()
            with self.assertRaises(sqlite3.IntegrityError):
                journal.claim(1)
            journal.save(1, {"data": "done"}, {"policy": {"time": 1}})
            self.assertEqual(journal.latest()["policy"]["time"], 1)

    def test_checkpoint_and_runtime_isolation(self):
        rows = sample_rows()
        with tempfile.TemporaryDirectory() as scratch:
            params = dict(rows=rows, ordered=tuple(rows), settings=Settings("proposed"),
                          initial=empty(), feedback=FeedbackConfig(0, 4), reward=Reward(),
                          seed=1, scenario="combined", block_size=4, optional=2,
                          make_engine=lambda req: (Engine(req, FakeDense), False), count_tokens=len,
                          provenance="synthetic")
            split = Path(scratch)/"resume.db"
            full = Path(scratch)/"fresh.db"
            partial = run(**params, checkpoint=split, stop_after=3)
            resumed = run(**params, checkpoint=split)
            uninterrupted = run(**params, checkpoint=full)
            self.assertEqual(resumed[:3], partial)
            for a, b in zip(resumed, uninterrupted, strict=True):
                for key in ("action", "features", "metrics", "delivered", "feedback_due", "feasible"):
                    self.assertEqual(a[key], b[key])
            with self.assertRaises(ValueError):
                run(**(params | {"seed": 2}), checkpoint=split)
            changed = {i: dataclasses.replace(r, references=()) for i, r in rows.items()}
            altered = run(**(params | {"rows": changed}), checkpoint=Path(scratch)/"changed.db")
            self.assertEqual(resumed[0]["action"], altered[0]["action"])
            self.assertEqual(resumed[0]["features"], altered[0]["features"])
            denied = rows | {"q0": dataclasses.replace(rows["q0"], partition="test")}
            with self.assertRaises(ValueError):
                run(**(params | {"rows": denied}), checkpoint=Path(scratch)/"denied.db")


if __name__ == "__main__":
    unittest.main()
