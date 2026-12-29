"""Bounded official train/dev observation collector. Never opens QASPER test."""

import argparse
from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter, perf_counter_ns

from app.adaptive.query_features import preprocess_query
from app.benchmark_data.embeddings_local import local_embedder
from app.benchmark_data.retrieval_indexes import persistent_chroma
from app.research2_benchmarks.datasets import records
from app.research2_benchmarks.integrity import digest as file_digest
from app.research2_benchmarks.retrieval import Engine, Request, identifier
from app.research2_benchmarks.smoke import ScopedChroma
from app.research2_benchmarks.windows_memory import physical_memory, process_memory
from app.research2_controller.policy import query_features
from app.research2_controller.run import canonical, digest
from app.research2_controller.simulation import key

DATA = Path("data/research-2/phase-4")
DESIGN = Path("docs/research-2/phase-4/design-lock.md")
CAPS = (384, 512, 640)
CALLS = (("bm25", 5), ("bm25", 10), ("bm25", 15), ("dense", 5), ("dense", 10))
PLANS = {"S": (0,), "E": (0, 2), "e10": (0, 1), "C": (0, 4), "H": (0, 1, 4),
         "D": (3,), "B": (0,), "F": (1, 4)}


def request(row):
    if row.dataset != "qasper" or row.partition not in {"train", "dev"}:
        raise ValueError("Phase 4 supports QASPER train and a bounded dev cohort only")
    return Request(row.id, row.query, "qasper-document", row.source_document_id, row.units)


def pool(partition):
    by_paper = {}
    for row in records("qasper", partition):
        if not row.query.strip() or not row.units:
            continue
        current = by_paper.get(row.source_document_id)
        if current is None or (key(402, "within-paper", row.id), row.id) < (
            key(402, "within-paper", current.id), current.id
        ):
            by_paper[row.source_document_id] = row
    return list(by_paper.values())


def demand(row):
    return len(preprocess_query(row.query).tokens), key(402, "stratum-tie", row.id), row.id


def selection(partition, cut=None):
    candidates = pool(partition)
    if cut is None:
        cut = sorted(map(demand, candidates))[len(candidates)//2]
    cut = tuple(cut)
    labels = {r.id: int(demand(r) >= cut) for r in candidates}
    count = 72 if partition == "train" else 24
    arms = {flag: sorted((r for r in candidates if labels[r.id] == flag),
                         key=lambda r: (key(402, partition, "cohort", r.id), r.id))[:count]
            for flag in (0, 1)}
    if min(map(len, arms.values())) != count:
        raise ValueError("Insufficient balanced document pool")
    slices = (("fit", 0, 24), ("fold-a", 24, 48), ("fold-b", 48, 72)) if partition == "train" else (
        ("development", 0, 24),)
    chosen = [(name, flag, r) for name, start, end in slices for flag, arm in arms.items()
              for r in arm[start:end]]
    return cut, chosen


def serialize(items):
    return json.dumps(items, ensure_ascii=False, separators=(",", ":"))


def evidence_metrics(ranking, packed, groups):
    if not groups:
        return dict(complete=None, partial=None, rank_complete=None, recall5=None, mrr5=None,ndcg5=None)
    from math import log2
    returned, supplied, top = set(ranking), set(packed), set(ranking[:5])
    relevant = set().union(*groups)
    return dict(
        complete=int(any(g <= supplied for g in groups)),
        partial=max(len(g & supplied)/len(g) for g in groups),
        rank_complete=int(any(g <= returned for g in groups)),
        recall5=max(len(g & top)/len(g) for g in groups),
        mrr5=next((1/i for i, p in enumerate(ranking[:5],1) if p in relevant),0.0),
        ndcg5=max(sum(1/log2(i+1) for i,p in enumerate(ranking[:5],1) if p in g)
                  /sum(1/log2(i+1) for i in range(1,min(len(g),5)+1)) for g in groups),
    )


def packing(documents, count, cap):
    items = []
    tokens = count("[]")
    for doc in documents:
        entry = {"id": identifier(doc), "text": doc.page_content}
        total = count(serialize([*items, entry]))
        if total <= cap:
            items.append(entry)
            tokens = total
    return [i["id"] for i in items], tokens


def observe(row, engine, count):
    groups = row.evidence_groups
    rankings, calls, probe_scores = [], [], ()
    for backend, depth in CALLS:
        start = perf_counter_ns()
        if backend == "bm25":
            found = engine.bm25.retrieve(row.query, k=depth)
            rank = tuple(v["document"] for v in found)
            if depth == 5:
                probe_scores = tuple(v["score"] for v in found)
        else:
            rank = engine.fetch(backend, row.query, depth)
        elapsed = perf_counter_ns()-start
        ids = {identifier(doc) for doc in rank}
        if len(rank)>depth or len(ids)!=len(rank) or not ids <= engine.by_id.keys():
            raise RuntimeError("Backend violated scope or result depth")
        rankings.append(rank)
        calls.append(dict(backend=backend, depth=depth, rows=len(rank), observed_ns=elapsed, ok=True))
    probe_ids = set(map(identifier, rankings[0]))
    actions = {}
    for action, plan in PLANS.items():
        if action in {"F","H"}:
            rank = engine.fuse(rankings[1],rankings[4])
        elif action == "C":
            rank = (*rankings[0], *(d for d in rankings[4] if identifier(d) not in probe_ids))
        else:
            rank = rankings[plan[-1]]
        ids = list(map(identifier,rank))
        rows = sum(calls[i]["rows"] for i in plan)
        if len(plan)>3 or rows>25:
            raise RuntimeError("Plan violates hard search cap")
        packed = {}
        for cap in CAPS:
            evidence, tokens = packing(rank,count,cap)
            values = evidence_metrics(ids,evidence,groups)
            values["novel"] = max((len(g & (set(evidence)-probe_ids))/len(g) for g in groups),default=0)
            values["novel_direct"] = values["partial"]
            packed[str(cap)] = dict(ids=evidence,tokens=tokens,**values)
        group_costs = [count(serialize([{"id":identifier(d),"text":d.page_content} for d in rank
                                      if identifier(d) in g])) for g in groups if g<=set(ids)]
        actions[action] = dict(rank=ids, starts=len(plan),rows=rows,call_indices=plan, packed=packed,
                              retrieved_tokens=count(serialize([{"id":identifier(d),"text":d.page_content}
                                                               for d in rank])),
                              min_ranked_group_tokens=min(group_costs,default=None))
    return dict(actions=actions,calls=calls,probe_scores=probe_scores,
                probe_distinct=len({d.page_content for d in rankings[0]}),
                query_features=query_features(row.query),groups=len(groups),
                answerability=row.answerability,
                mapping_issues=sorted({issue for ref in row.references for issue in ref.issues}))


def matched_live(row, engine, count, observed):
    """Independently re-execute the Phase 3 plans at the original 512 cap."""
    from app.research2_controller.budget import BlockBudget, Execution
    checked = {}
    for action in ("S","E","C","H","D","B","F"):
        execution=Execution(request(row),engine,BlockBudget.begin(1,1,2),count,direct=action in "DBF")
        if action not in "DBF":
            execution.start_probe()
        live=execution.finish(action)
        offline=observed["actions"][action]
        packed=offline["packed"]["512"]
        identical = (list(live.ranked_ids)==offline["rank"] and list(live.packed_ids)==packed["ids"]
                     and live.packed_tokens==packed["tokens"] and len(live.calls)==offline["starts"]
                     and sum(c.rows for c in live.calls)==offline["rows"] and not live.violations
                     and not live.errors)
        checked[action]=dict(identical=identical,live_elapsed_ns=live.elapsed_ns)
        if not identical:
            raise RuntimeError(f"Phase 3 live and Phase 4 replay disagree for {row.id}/{action}")
    return checked


def collect(partition, root):
    if partition not in {"train","dev"}:
        raise ValueError("Official test is unavailable to this collector")
    selection_proof = None
    if partition == "dev":
        freeze = json.loads((root/"training-freeze.json").read_text())
        if freeze["training_input_sha256"] != file_digest(root/"train.sqlite3"):
            raise ValueError("Development execution requires the frozen training observation digest")
        selection_proof = file_digest(root/"training-freeze.json")
    mem = physical_memory()
    if mem.available < 2*1024**3:
        raise RuntimeError(f"Available RAM below 2 GiB: {mem.available} bytes")
    start = perf_counter()
    cut, chosen = selection(partition, None if partition=="train" else freeze["cut"])
    path = root/f"{partition}.sqlite3"
    specification = dict(partition=partition, design=file_digest(DESIGN),
                         code=file_digest(Path(__file__)), selection_proof=selection_proof,
                         cut=cut, count=len(chosen),
                         fingerprint=digest([(f,h,asdict(r)) for f,h,r in chosen]))
    print(f"{partition}: {len(chosen)} selected distinct papers",flush=True)
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA synchronous=FULL")
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS plan(id INTEGER PRIMARY KEY CHECK(id=0), payload TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS observations(id TEXT PRIMARY KEY, payload TEXT)")
            db.execute("INSERT OR IGNORE INTO plan VALUES(0,?)",(canonical(specification),))
        if db.execute("SELECT payload FROM plan").fetchone() != (canonical(specification),):
            raise ValueError("Observation checkpoint fingerprint changed")
        done = {row[0] for row in db.execute("SELECT id FROM observations")}
        if not done <= {row.id for _,_,row in chosen}:
            raise ValueError("Unexpected completed IDs")
        if len(done) < len(chosen):
            embed, model, _, setup_seconds = local_embedder()
            tokenizer = embed._client.tokenizer
            config = canonical(model)
            with db:
                db.execute("CREATE TABLE IF NOT EXISTS embedding(id INTEGER PRIMARY KEY CHECK(id=0), payload TEXT)")
                db.execute("INSERT OR IGNORE INTO embedding VALUES(0,?)",(config,))
            if db.execute("SELECT payload FROM embedding").fetchone() != (config,):
                raise ValueError("Model/settings checkpoint fingerprint changed")
            def count(text):
                return len(tokenizer.encode(text,add_special_tokens=True,truncation=False,verbose=False))
            for position,(fold,flag,row) in enumerate(chosen):
                if row.id in done:
                    continue
                init = perf_counter_ns()
                req = request(row)
                with TemporaryDirectory(prefix="qasper-phase4-") as scratch:
                    folder = Path(scratch)
                    with persistent_chroma(folder/"chroma",folder) as client:
                        engine=Engine(req, None)
                        engine.dense=ScopedChroma(client,engine.documents,embed)
                        index_ns=perf_counter_ns()-init
                        observation=observe(row,engine,count)
                        if partition=="train" and position in {0,1,48,49,96,97}:
                            observation["matched_live"]=matched_live(row,engine,count,observation)
                observation.update(id=row.id,doc=row.source_document_id,fold=fold,stratum=flag,
                                   index_ns=index_ns,scope_units=len(req.units))
                with db:
                    db.execute("INSERT INTO observations VALUES(?,?)",(row.id,canonical(observation)))
                if (position+1)%12==0:
                    print(f"{partition}: {position+1}/{len(chosen)} committed",flush=True)
        else:
            setup_seconds=0.0
        if db.execute("PRAGMA quick_check").fetchone()!=("ok",):
            raise RuntimeError("Observation database failed integrity check")
    report=dict(rows=len(chosen),seconds=perf_counter()-start,
                peak_working_set_bytes=process_memory().peak, available_start_bytes=mem.available,
                model_load_seconds=setup_seconds,initially_reused=len(done),plan=specification)
    target=root/f"{partition}-collector.json"
    if not target.exists():
        with target.open("x",encoding="utf-8") as stream:
            json.dump(report,stream,indent=2)
    print(report,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("partition",choices=("train","dev"))
    parser.add_argument("--root",type=Path,default=DATA)
    args=parser.parse_args()
    collect(args.partition,args.root)
