"""Aggregate the sealed Phase 4B replay and matched live observations."""

from collections import Counter, defaultdict
from contextlib import closing
from csv import DictWriter
import json
from statistics import mean, median
import sqlite3

import numpy as np

from app.research2_development.replay import load

from .allocation import read_packing
from .repack import ROOT, SOURCE


def rows(path, query):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError(f"Database validation failed for {path.name}")
        return [tuple(json.loads(value) for value in line) for line in db.execute(query)]


def csv(name, table):
    with (ROOT/name).open("x", newline="", encoding="utf-8") as stream:
        writer = DictWriter(stream, fieldnames=tuple(table[0]))
        writer.writeheader()
        writer.writerows(table)


def pair_summary(label, metric, differences, seed=401):
    x = np.asarray([mean(differences[doc]) for doc in sorted(differences)])
    rng = np.random.default_rng(seed)
    draw = x[rng.integers(len(x), size=(2000,len(x)))].mean(axis=1)
    lo, hi = np.quantile(draw, (.025, .975))
    return dict(contrast=label, metric=metric, papers=len(x), difference=float(x.mean()),
                lo=float(lo), hi=float(hi))


def allocate(partition):
    archive = rows(ROOT/f"{partition}-allocation.sqlite3", "SELECT config,summary,trace FROM cases")
    earlier = rows(SOURCE/f"{partition}-replay.sqlite3", "SELECT config,trace FROM replays")
    historical = {(c["name"],c["fold"],c["scenario"],c["seed"]):trace for c,trace in earlier
                  if c["name"] in {"compare-linucb","compare-fixed-bm25","compare-query-ridge"}}
    original_labels = {"reservation":"compare-linucb","fixed-bm25":"compare-fixed-bm25",
                       "query-ridge":"compare-query-ridge"}
    grouped = defaultdict(list)
    for case, summary, trace in archive:
        grouped[case["label"]].append((case,summary,trace))
        assert len(trace)==48 and summary["violations"]==0
        assert all(1 <= r["starts"] <= 3 and r["rows"]<=25 and r["tokens"]<=640
                   and r["remaining"]>=r["futures"] for r in trace)
        assert sum(r["starts"] for r in trace) <= 72
        if case["label"]=="fixed-window":
            assert all(sum(r["starts"]-1 for r in trace[i:i+8]) <=4 for i in range(0,len(trace),8))
        if case["label"] in original_labels and case["mode"]=="rank":
            key = (original_labels[case["label"]],case["fold"],case["scenario"],case["seed"])
            for old,new in zip(historical[key],trace,strict=True):
                for a,b in (("item","id"),("action","action"),("complete","coverage"),
                            ("starts","starts"),("rows","rows"),("tokens","tokens")):
                    assert old[a] == new[b], (partition,key,a,old[a],new[b])
    table, comparisons = [], []
    base = {(c["fold"],c["scenario"],c["seed"]):t for c,_,t in grouped["reservation"]}
    for label, group in sorted(grouped.items()):
        actions = Counter()
        for _,s,_ in group:
            actions.update(s["actions"])
        table.append(dict(partition=partition, method=label, cells=len(group), decisions=sum(s["arrivals"] for _,s,_ in group),
                          eligible=sum(s["eligible"] for _,s,_ in group), complete=mean(s["coverage"] for _,s,_ in group),
                          partial=mean(s["partial"] for _,s,_ in group),
                          ranked_complete=mean(s["rank_coverage"] for _,s,_ in group),
                          pack_losses=sum(s["pack_loss"] for _,s,_ in group), starts=mean(s["starts"] for _,s,_ in group),
                          materialized_rows=mean(s["rows"] for _,s,_ in group), tokens=mean(s["tokens"] for _,s,_ in group),
                          views=sum(s["reuse_views"] for _,s,_ in group),
                          violations=sum(s["violations"] for _,s,_ in group), actions=json.dumps(actions,sort_keys=True)))
        samples = {k:defaultdict(list) for k in ("coverage","starts","rows","tokens")}
        for c,_,trial in group:
            comparison = base[c["fold"],c["scenario"],c["seed"]]
            for a,b in zip(trial,comparison,strict=True):
                assert a["doc"]==b["doc"]
                for metric, changes in samples.items():
                    if a[metric] is not None:
                        changes[a["doc"]].append(a[metric]-b[metric])
        if label!="reservation":
            comparisons.extend(dict(partition=partition,**pair_summary(f"{label} minus reservation", m, values))
                               for m,values in samples.items())
    return table, comparisons


def pack_pairs(partition):
    _, source = load(SOURCE, partition)
    packed = read_packing(partition, source)
    alternatives=[]
    for alternative in ("diverse","pairs"):
        docs=defaultdict(list)
        for item, arms in packed.items():
            row=source[item]
            if row["fold"]=="fit":
                continue
            for action, baseline in arms["rank"].items():
                other=arms[alternative][action]
                if baseline["complete"] is not None:
                    docs[row["doc"]].append(other["complete"]-baseline["complete"])
        alternatives.append(dict(partition=partition,**pair_summary(f"{alternative} minus rank","coverage",docs)))
    return alternatives


def timing():
    papers=rows(ROOT/"live-timing.sqlite3","SELECT body FROM papers")
    assert len(papers)==12
    cases=defaultdict(list)
    matched={}
    for paper, in papers:
        assert len(paper["trials"])==48
        for row in paper["trials"]:
            cases[row["action"],row["reuse"],row["packer"]].append(row)
            idx=(paper["doc"], row["repetition"], row["action"], row["packer"])
            entry=matched.setdefault(idx,{})
            entry[row["reuse"]]=row
    for pair in matched.values():
        assert len(pair)==2
        for f in ("ranked","packed","tokens","rows"):
            assert pair[True][f]==pair[False][f]
    table=[]
    for (a,reuse,mode), trials in sorted(cases.items()):
        proc=lambda k:mean(r[k] for r in trials)/1e6
        wall=lambda k:median(r[k] for r in trials)/1e6
        table.append(dict(action=a,reuse=reuse,packer=mode,n=len(trials),
                          starts=mean(r["starts"] for r in trials), rows=mean(r["rows"] for r in trials),
                          avg_tokens=mean(r["tokens"] for r in trials),
                          median_retrieval_ms=wall("retrieval_ns"),median_packing_ms=wall("packing_ns"),
                          median_full_ms=wall("wall_ns"),p95_full_ms=float(np.percentile(
                              [r["wall_ns"] for r in trials],95))/1e6,
                          mean_retrieval_cpu_ms=proc("retrieval_cpu_ns"),mean_packing_cpu_ms=proc("packing_cpu_ns"),
                          mean_cpu_ms=proc("cpu_ns")))
    intervals=[]
    for action in "SECH":
        for metric in ("retrieval_ns","wall_ns","retrieval_cpu_ns","starts"):
            docs=defaultdict(list)
            for (doc, rep, a, mode), pair in matched.items():
                if a==action and mode=="rank":
                    units=1 if metric=="starts" else 1e6
                    docs[doc].append((pair[True][metric]-pair[False][metric])/units)
            intervals.append(dict(action=action,**pair_summary("reuse minus original",metric.replace("_ns","_ms"),docs)))
    return table, intervals


if __name__=="__main__":
    summary, paired, packer = [], [], []
    for partition in ("train","dev"):
        results, differences=allocate(partition)
        summary.extend(results)
        paired.extend(differences)
        packer.extend(pack_pairs(partition))
    live, live_paired=timing()
    csv("allocation-results.csv",summary)
    csv("allocation-paired.csv",paired)
    csv("packing-paired.csv",packer)
    csv("live-timing-summary.csv",live)
    csv("live-timing-paired.csv",live_paired)
    print(f"Reconciled {sum(r['decisions'] for r in summary)} replay decisions and {sum(r['n'] for r in live)} live trials.")
