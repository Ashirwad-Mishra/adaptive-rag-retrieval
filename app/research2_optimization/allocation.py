"""Bounded Phase 4B allocation replay with evaluator-only gold."""

import argparse
from collections import Counter
from contextlib import closing
from dataclasses import dataclass, replace
import json
from pathlib import Path
import sqlite3
from statistics import mean, median
from time import perf_counter
from types import MappingProxyType

import numpy as np

from app.research2_benchmarks.integrity import digest as file_digest
from app.research2_benchmarks.windows_memory import process_memory
from app.research2_controller.budget import BlockBudget, DIRECT, FOLLOWUPS
from app.research2_controller.policy import Choice, Decision, Policy, Settings
from app.research2_controller.run import canonical, digest
from app.research2_controller.simulation import FeedbackQueue, draw, simulated_service, workload
from app.research2_development.replay import (
    Profile, SCENARIOS, SEEDS, Spec, load, raw, receipt_config, train_initial,
)

from .gate import Admission, plan
from .packing import PACKERS
from .repack import CAP, DESIGN, ROOT, SOURCE

PROFILE = Profile(640, 50, 15)
SETTINGS = Settings("linucb", alpha=.15, epsilon=.05)
METHODS = ("reservation", "fixed-window", "reservation-reuse", "gain", "gain-reuse",
           "fixed-bm25", "query-ridge")


def read_packing(partition, rows):
    path = ROOT / f"{partition}-packing.sqlite3"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        meta = json.loads(db.execute("SELECT body FROM meta").fetchone()[0])
        packed = {i: json.loads(v) for i, v in db.execute("SELECT id,body FROM packing")}
    if (meta["source"] != file_digest(SOURCE / f"{partition}.sqlite3")
            or meta["design"] != file_digest(DESIGN) or rows.keys() != packed.keys()):
        raise ValueError("Packing provenance mismatch")
    if partition == "dev" and meta["freeze"] != file_digest(ROOT / "selection-freeze.json"):
        raise ValueError("Development repacking not bound to the training decision")
    return packed


def pack_summary(rows, packed, folds):
    results = {}
    for mode in PACKERS:
        results[mode] = {}
        for fold in folds:
            items = [p for i, outcomes in packed.items() if rows[i]["fold"] == fold
                     for p in outcomes[mode].values()]
            valid = [v for v in items if v["complete"] is not None]
            ranked = sum(p["rank_complete"] for p in valid)
            results[mode][fold] = dict(
                eligible=len(valid), ranked_complete=ranked, complete=sum(p["complete"] for p in valid),
                rate=mean(p["complete"] for p in valid), partial=mean(p["partial"] for p in valid),
                pack_loss=sum(bool(p["rank_complete"] and not p["complete"]) for p in valid),
                mean_tokens=mean(p["tokens"] for p in items), median_cpu_ns=median(p["cpu_ns"] for p in items),
                median_wall_ns=median(p["pack_ns"] for p in items),
                median_serializations=median(p["serializations"] for p in items),
            )
    return results


def pick_packer(summary):
    def avg(mode, key):
        return mean(v[key] for v in summary[mode].values())

    baseline = summary["rank"]
    accepted = ["rank"]
    for name in PACKERS[1:]:
        if (avg(name, "rate") - avg("rank", "rate") >= .015
                and avg(name, "median_cpu_ns") <= 2 * avg("rank", "median_cpu_ns")
                and all(summary[name][fold]["rate"] >= b["rate"] - .02 for fold, b in baseline.items())):
            accepted.append(name)
    return min(accepted, key=lambda mode: (-avg(mode, "rate"), avg(mode, "median_cpu_ns"), mode))


def training_priors(rows, packed, mode, spec):
    selected = []
    for item, row in rows.items():
        if row["fold"] != "fit":
            continue
        actions = {}
        for name, entry in row["actions"].items():
            if name not in packed[item][mode]:
                continue
            quality = packed[item][mode][name]
            # The frozen reward uses only complete coverage. Retain the schema's zero novelty.
            actions[name] = entry | {"packed": {str(CAP): quality | {"novel": 0, "novel_direct": 0}}}
        selected.append(row | {"actions": actions})
    return {direct: train_initial(selected, PROFILE, spec, direct) for direct in (False, True)}


def gain_choice(policy, x, actions, optional, view, service, u):
    if len(actions) == 1:
        return Choice(actions[0], 1.0)
    values = {}
    for action in actions:
        v = policy.matrices[action] + policy.settings.regularizer * np.eye(len(x))
        b = policy.vectors[action] + policy.settings.regularizer * np.asarray(policy.initial.weights[action])
        mx = np.linalg.solve(v, np.column_stack((b, x)))
        values[action] = np.clip(x @ mx[:, 0], 0, 1) + policy.settings.alpha * np.sqrt(max(0, x @ mx[:, 1]))
    target = view.extra_limit * (view.position - 1) / view.size
    pace = max(0., .04 + .10 * (view.spent - target) / max(1, view.extra_limit))
    scores = {"S": 0.}
    for action in actions:
        if action == "S":
            continue
        extra_steps = optional[action]
        units = sum(.25 if s.reuse else 1 + .1 * service[s.backend] for s in extra_steps)
        scores[action] = (values[action] - values["S"]) / units - pace
    best = max(actions, key=lambda a: (round(scores[a], 12), -tuple(FOLLOWUPS).index(a)))
    eps = policy.settings.epsilon
    selected = actions[min(int(u / eps * len(actions)), len(actions) - 1)] if u < eps else best
    return Choice(selected, eps/len(actions) + (1-eps if selected == best else 0))


def replay(rows, packed, order, method, mode, priors, spec, scenario, seed):
    block = BlockBudget.begin(len(order), 100, 50)
    queue = FeedbackQueue()
    decisions = {}
    service = {"bm25": .3, "dense": 1.}
    direct = method in DIRECT_NAMES
    settings = Settings(method) if direct else SETTINGS
    policy = Policy(settings, priors[direct])
    reuse = method.endswith("-reuse")
    runs = []
    window_spent = 0
    optional = {a: plan(a, reuse)[1:] for a in FOLLOWUPS}
    state = receipt_config(spec, scenario)
    for time, item in enumerate(order, 1):
        row = rows[item]
        policy.advance(time)
        updates = sum(policy.update(e, decisions[e.origin]) for e in queue.deliver(time))
        if (time - 1) % 8 == 0:
            window_spent = 0
        allowance = 4-window_spent if method == "fixed-window" else None
        ledger = Admission(block, allowance)
        # The interpreter receives only the executed call's stored rows.
        completed = []

        def dispatch(step):
            ledger.dispatch(step)
            if step.reuse:
                if 0 not in completed:
                    raise RuntimeError("No lexical probe state")
            else:
                service[step.backend] = simulated_service(step.backend, time, len(order), scenario)
            ledger.returned(step, row["calls"][step.index]["rows"])
            completed.append(step.index)

        if direct:
            feasible = tuple(a for a in DIRECT if ledger.permits(plan(a, False)))
            view = replace(block.view(), extras=block.extras-1, spent=block.spent+1)
            x = priors[True].transform(row["query_features"])
        else:
            # Use pre-arrival telemetry for policy features, even when the current probe is observed.
            previous = service.copy()
            dispatch(plan("S", reuse)[0])
            feasible = tuple(a for a in FOLLOWUPS if ledger.permits(optional[a]))
            view = block.view()
            x = priors[False].transform(raw(row, view.extras/max(1, view.extra_limit), previous, True))
        visible = service if direct else previous
        u = draw(seed, scenario, "explore", item)
        choice = (gain_choice(policy, x, feasible, optional, view, MappingProxyType(visible), u)
                  if method.startswith("gain") else policy.choose(x, feasible, view,
                                                                 MappingProxyType(visible), uniform=u))
        for step in (plan(choice.action, False) if direct else optional[choice.action]):
            dispatch(step)
        window_spent += ledger.starts-1
        metrics = packed[item][mode][choice.action]
        if tuple(completed) != tuple(row["actions"][choice.action]["call_indices"]):
            raise RuntimeError("Unexpected reconstructed ranking")
        if ledger.rows != row["actions"][choice.action]["rows"] or metrics["tokens"] > CAP:
            raise RuntimeError("Rank materialization or packing accounting differs")
        if block.remaining < block.size-block.position:
            raise RuntimeError("Future mandatory slots were consumed")
        decisions[time] = Decision(time, choice.action, tuple(x))
        status, due = queue.enqueue(origin=time, action=choice.action, item=item, grade=metrics["complete"],
                                    cfg=state, seed=seed)
        runs.append(dict(id=item, doc=row["doc"], time=time, action=choice.action,
                         probability=choice.probability, feasible=feasible, starts=ledger.starts,
                         rows=ledger.rows, views=ledger.views, futures=block.size-block.position,
                         remaining=block.remaining, coverage=metrics["complete"], partial=metrics["partial"],
                         rank_complete=metrics["rank_complete"], tokens=metrics["tokens"],
                         feedback=status, due=due, updates=updates, violation=0))
    return runs


DIRECT_NAMES = {"fixed-bm25", "query-ridge"}


def summarize(trace):
    valid = [r for r in trace if r["coverage"] is not None]
    return dict(arrivals=len(trace), eligible=len(valid), coverage=mean(r["coverage"] for r in valid),
                partial=mean(r["partial"] for r in valid),
                rank_coverage=mean(r["rank_complete"] for r in valid),
                pack_loss=sum(bool(r["rank_complete"] and not r["coverage"]) for r in valid),
                starts=mean(r["starts"] for r in trace), rows=mean(r["rows"] for r in trace),
                tokens=mean(r["tokens"] for r in trace), reuse_views=sum(r["views"] for r in trace),
                actions=dict(Counter(r["action"] for r in trace)),
                updates=sum(r["updates"] for r in trace), violations=sum(r["violation"] for r in trace))


def evaluate_partition(db, corpus, packed, folds, modes, spec):
    by_mode = {mode: training_priors(corpus["train"], packed["train"], mode, spec) for mode in set(modes.values())}
    partition = "dev" if folds == ("development",) else "train"
    rows, results = corpus[partition], {}
    for label, mode in modes.items():
        method = "reservation" if label == "phase4-anchor" else label
        entries = []
        for fold in folds:
            members = [(i, bool(r["stratum"])) for i, r in rows.items() if r["fold"] == fold]
            for scenario in SCENARIOS:
                for seed in SEEDS:
                    order = workload(members, scenario, seed)
                    case = dict(label=label, method=method, mode=mode, fold=fold, scenario=scenario, seed=seed)
                    cid = digest(case)
                    saved = db.execute("SELECT summary FROM cases WHERE cid=?", (cid,)).fetchone()
                    if saved:
                        summary = json.loads(saved[0])
                    else:
                        trace = replay(rows, packed[partition], order, method, mode, by_mode[mode],
                                       spec, scenario, seed)
                        summary = summarize(trace)
                        with db:
                            db.execute("INSERT INTO cases VALUES(?,?,?,?)",
                                       (cid, canonical(case), canonical(summary), canonical(trace)))
                    entries.append((case, summary))
        results[label] = entries
        print(f"{partition} {label}: {len(entries)} committed cells", flush=True)
    return results


def find_allocation(entries):
    baseline = entries["reservation"]

    def avg(group, key, fold=None):
        return mean(m[key] for case, m in group if fold is None or case["fold"] == fold)

    survivors = ["reservation"]
    for method in ("reservation-reuse", "gain", "gain-reuse"):
        group = entries[method]
        quality, start = avg(group, "coverage"), avg(group, "starts")
        bquality, bstart = avg(baseline, "coverage"), avg(baseline, "starts")
        stable = all(avg(group, "coverage", f) >= avg(baseline, "coverage", f)-.02
                     for f in ("fold-a", "fold-b"))
        if stable and ((quality >= bquality-.01 and start <= .9*bstart)
                       or (quality >= bquality+.015 and start <= bstart)):
            survivors.append(method)
    return min(survivors, key=lambda m: (-avg(entries[m], "coverage"), avg(entries[m], "starts"),
                                         ("reservation", "reservation-reuse", "gain", "gain-reuse").index(m)))


def replay_partition(partition):
    started = perf_counter()
    freeze = ROOT / "selection-freeze.json"
    if partition == "dev" and not freeze.exists():
        raise ValueError("No training selection freeze")
    earlier = json.loads((SOURCE / "training-freeze.json").read_text())
    options = Spec(**earlier["proposed_options"])
    assert options.novel == options.cost == 0 and options.normalization == "raw"
    corpus = {p: load(SOURCE, p)[1] for p in (("train",) if partition == "train" else ("train", "dev"))}
    packed = {p: read_packing(p, rows) for p, rows in corpus.items()}
    folds = ("fold-a", "fold-b") if partition == "train" else ("development",)
    packers = pack_summary(corpus[partition], packed[partition], folds)
    mode = pick_packer(packers) if partition == "train" else json.loads(freeze.read_text())["packer"]
    modes = {m: mode for m in METHODS}
    if mode != "rank":
        modes["phase4-anchor"] = "rank"
    from . import gate
    provenance = canonical(dict(partition=partition, design=file_digest(DESIGN), code=file_digest(Path(__file__)),
                                gate=file_digest(Path(gate.__file__)), mode=mode, frozen=file_digest(
                                    SOURCE / "training-freeze.json"),
                                packing={p:file_digest(ROOT/f"{p}-packing.sqlite3") for p in corpus}))
    with closing(sqlite3.connect(ROOT / f"{partition}-allocation.sqlite3")) as db:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS plan (id INTEGER PRIMARY KEY CHECK(id=0), body TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS cases (cid TEXT PRIMARY KEY,config TEXT,summary TEXT,trace TEXT)")
            db.execute("INSERT OR IGNORE INTO plan VALUES(0,?)", (provenance,))
        if db.execute("SELECT body FROM plan WHERE id=0").fetchone() != (provenance,):
            raise ValueError("Allocation replay inputs changed")
        entries = evaluate_partition(db, corpus, packed, folds, modes, options)
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Checkpoint failed integrity")
    if partition == "train":
        result = dict(packer=mode, allocation=find_allocation(entries), profile=dict(cap=640, quota=50, depth=15),
                      packing_sha256=file_digest(ROOT/"train-packing.sqlite3"),
                      allocation_sha256=file_digest(ROOT/"train-allocation.sqlite3"),
                      design_sha256=file_digest(DESIGN))
        if not freeze.exists():
            with freeze.open("x", encoding="utf-8") as f:
                json.dump(result, f, indent=2)
        elif json.loads(freeze.read_text()) != result:
            raise ValueError("Stored freeze changed")
        print(f"Training freeze: {result}", flush=True)
    path = ROOT / f"{partition}-allocation-runtime.json"
    if not path.exists():
        path.write_text(json.dumps(dict(seconds=perf_counter()-started, peak_working_set_bytes=process_memory().peak,
                                        packing=packers), indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("partition", choices=("train", "dev"))
    replay_partition(parser.parse_args().partition)
