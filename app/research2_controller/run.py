"""Training-only execution harness. Policy receives no benchmark records."""

from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from types import MappingProxyType
import sqlite3
from contextlib import closing

from app.research2_benchmarks.retrieval import pack, training_request

from .budget import BlockBudget, Execution
from .policy import Decision, Policy, query_features, raw_features
from .simulation import FeedbackQueue, draw, evaluate, simulated_service


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode("utf-8")).hexdigest()


class Checkpoint:
    def __init__(self, db, config):
        self.db = db
        value = canonical(config)
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS run (id INTEGER PRIMARY KEY CHECK(id=0), config TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS steps (round INTEGER PRIMARY KEY, trace TEXT, state TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS inflight (id INTEGER PRIMARY KEY CHECK(id=0), round INTEGER)")
            db.execute("INSERT OR IGNORE INTO run VALUES(0,?)", (value,))
        if db.execute("SELECT config FROM run WHERE id=0").fetchone() != (value,):
            raise ValueError("Checkpoint configuration mismatch")
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Checkpoint failed SQLite integrity check")

    def latest(self):
        if self.db.execute("SELECT round FROM inflight").fetchone() is not None:
            raise RuntimeError("Interrupted arrival may have dispatched retrieval. Do not replay this checkpoint.")
        row = self.db.execute("SELECT round,state FROM steps ORDER BY round DESC LIMIT 1").fetchone()
        if row is None:
            return None
        if self.db.execute("SELECT COUNT(*) FROM steps").fetchone()[0] != row[0]:
            raise ValueError("Checkpoint has a gap")
        result = json.loads(row[1])
        if result["policy"]["time"] != row[0]:
            raise ValueError("Checkpoint state clock differs from journal")
        return result

    def decisions(self):
        return {t: Decision(t, data["action"], tuple(data["features"]))
                for t, payload in self.db.execute("SELECT round,trace FROM steps")
                for data in (json.loads(payload),)}

    def claim(self, time):
        """Durably claim one arrival before its first possible backend call."""
        with self.db:
            inserted = self.db.execute(
                "INSERT INTO inflight SELECT 0,? WHERE ? = (SELECT COALESCE(MAX(round),0)+1 FROM steps)",
                (time, time),
            )
            if inserted.rowcount != 1:
                raise RuntimeError("Stale arrival claim")

    def save(self, time, trace, state):
        with self.db:
            if self.db.execute("DELETE FROM inflight WHERE id=0 AND round=?", (time,)).rowcount != 1:
                raise RuntimeError("No durable matching arrival claim")
            self.db.execute("INSERT INTO steps VALUES(?,?,?)", (time, canonical(trace), canonical(state)))

    def traces(self):
        return [json.loads(trace) for trace, in self.db.execute("SELECT trace FROM steps ORDER BY round")]


def run(*, rows, ordered, settings, initial, feedback, reward, seed, scenario, block_size,
        optional, make_engine, count_tokens, checkpoint, provenance, stop_after=None):
    if (not ordered or len(set(ordered)) != len(ordered)
            or set(ordered) != rows.keys()
            or any(row.partition != "train" or row.dataset != "qasper" for row in rows.values())
            or any(row.id != k for k, row in rows.items())):
        raise ValueError("Phase 3 harness requires a complete unique QASPER training order")
    if type(block_size) is not int or block_size < 1 or type(optional) is not int or optional < 0:
        raise ValueError("Invalid workload block settings")
    config = dict(version="research2-controller-v1", provenance=provenance, order=ordered,
                  rows=digest([asdict(rows[i]) for i in ordered]),
                  settings=asdict(settings), initial=asdict(initial), feedback=asdict(feedback),
                  reward=asdict(reward), seed=seed, scenario=scenario, block_size=block_size,
                  optional=optional)
    policy, queue = Policy(settings, initial), FeedbackQueue()
    service = {"bm25": 0.3, "dense": 1.0}
    with closing(sqlite3.connect(Path(checkpoint))) as db:
        db.execute("PRAGMA synchronous=FULL")
        journal = Checkpoint(db, config)
        prior = journal.latest()
        decisions = journal.decisions()
        block = None
        if prior is not None:
            policy.restore(prior["policy"])
            queue.restore(prior["queue"])
            service = prior["service"]
            block = BlockBudget(**prior["block"])
        ceiling = len(ordered) if stop_after is None else min(stop_after, len(ordered))
        for time in range(policy.time + 1, ceiling + 1):
            item = ordered[time - 1]
            policy.advance(time)
            delivered = []
            for event in queue.deliver(time):
                decision = decisions.get(event.origin)
                if decision is None:
                    raise ValueError("Feedback for a nonexistent executed decision")
                applied = policy.update(event, decision)
                delivered.append(dict(origin=event.origin, due=event.due, applied=applied))
            if (time - 1) % block_size == 0:
                block = BlockBudget.begin(min(block_size, len(ordered)-time+1), block_size, optional)
            journal.claim(time)
            request = training_request(rows[item], "qasper-document")
            engine, index_reused = make_engine(request)
            execution = Execution(request, engine, block, count_tokens, direct=settings.direct)
            if settings.direct:
                features = query_features(request.query)
            else:
                execution.start_probe()
                features = raw_features(request.query, execution.probe, execution.probe_scores, block, service)
            transformed = initial.transform(features)
            actions = execution.admitted()
            choice = policy.choose(transformed, actions, block.view(), MappingProxyType(service),
                                   uniform=draw(seed, scenario, "exploration", item))
            receipt = execution.finish(choice.action)
            decision = Decision(time, choice.action, tuple(transformed))
            decisions[time] = decision
            probe_ids = tuple(doc.metadata["chunk_id"] for doc in execution.probe or ())
            groups = rows[item].evidence_groups
            metrics = evaluate(groups, receipt.ranked_ids, receipt.packed_ids,
                               probe_ids, max(0, len(receipt.calls)-1), reward)
            probe_packed = pack(execution.probe, count_tokens)[0] if execution.probe is not None else None
            metrics["incremental_complete_offline"] = (
                metrics["complete"] - int(any(group <= set(probe_packed) for group in groups))
                if probe_packed is not None and metrics["complete"] is not None else None
            )
            status, due = queue.enqueue(origin=time, action=choice.action, item=item,
                                        grade=metrics["reward"], cfg=feedback, seed=seed)
            simulated = []
            for call in receipt.calls:
                if call.ok:
                    value = simulated_service(call.backend, time, len(ordered), scenario)
                    service[call.backend] = value
                    simulated.append(dict(backend=call.backend, units=value))
            trace = dict(time=time, item=item, action=choice.action, action_probability=choice.probability,
                         features=tuple(transformed), feasible=actions, feedback_status=status, feedback_due=due,
                         delivered=delivered, retrieval=receipt.trace(), metrics=metrics,
                         simulated_service=simulated, optional_remaining=block.extras,
                         scope_index_reused=index_reused)
            journal.save(time, trace, dict(policy=policy.snapshot(), queue=queue.snapshot(),
                                          service=service, block=asdict(block)))
        return journal.traces()
