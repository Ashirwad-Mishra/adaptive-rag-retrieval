"""Matched local timing of retrieval and packers on bounded QASPER development papers."""

from contextlib import closing
from itertools import product
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter, perf_counter_ns, process_time_ns

from app.benchmark_data.embeddings_local import local_embedder
from app.benchmark_data.retrieval_indexes import persistent_chroma
from app.research2_benchmarks.datasets import records
from app.research2_benchmarks.integrity import digest as file_digest
from app.research2_benchmarks.retrieval import Engine, identifier
from app.research2_benchmarks.smoke import ScopedChroma
from app.research2_benchmarks.windows_memory import physical_memory, process_memory
from app.research2_controller.budget import BlockBudget
from app.research2_controller.run import canonical
from app.research2_controller.simulation import key
from app.research2_development.collect import request
from app.research2_development.replay import load

from .allocation import read_packing
from .gate import Admission, SparseUse, plan
from .packing import PACKERS, Passage, pack
from .repack import CAP, DESIGN, ROOT, SOURCE, local_tokenizer


def execute(req, engine, action, reuse, packer, count):
    start, cpu = perf_counter_ns(), process_time_ns()
    ledger = Admission(BlockBudget.begin(1, 1, 2))
    steps = plan(action, reuse)
    if not ledger.permits(steps):
        raise ValueError("Live plan denied before dispatch")
    access = SparseUse(engine, req.query, reuse)
    found = []
    calls = []
    for step in steps:
        ledger.dispatch(step)
        began = perf_counter_ns()
        docs = access(step)
        elapsed = perf_counter_ns() - began
        ids = tuple(map(identifier, docs))
        if len(ids) != len(set(ids)) or not set(ids) <= engine.by_id.keys():
            raise ValueError("Invalid returned candidate scope")
        ledger.returned(step, len(ids))
        calls.append(dict(backend=step.backend, depth=step.depth, reused=step.reuse,
                          rows=len(ids), wall_ns=elapsed))
        found.append(docs)
    if action == "H":
        ranking = engine.fuse(found[1], found[2])
    elif action == "C":
        known = {identifier(d) for d in found[0]}
        ranking = (*found[0], *(d for d in found[1] if identifier(d) not in known))
    else:
        ranking = found[-1]
    end_retrieval, end_cpu = perf_counter_ns(), process_time_ns()
    ids, tokens, serializations = pack(req.query, tuple(Passage(identifier(d), d.page_content)
                                                         for d in ranking), count, CAP, packer)
    end, finished_cpu = perf_counter_ns(), process_time_ns()
    return dict(action=action, reuse=reuse, packer=packer,
                ranked=tuple(map(identifier, ranking)), packed=ids, tokens=tokens,
                starts=ledger.starts, rows=ledger.rows, views=ledger.views, calls=calls,
                retrieval_ns=end_retrieval-start, packing_ns=end-end_retrieval, wall_ns=end-start,
                retrieval_cpu_ns=end_cpu-cpu, packing_cpu_ns=finished_cpu-end_cpu,
                cpu_ns=finished_cpu-cpu, serializations=serializations)


def live():
    started = perf_counter()
    memory = physical_memory()
    if memory.available < 2 * 1024**3:
        raise RuntimeError("At least 2 GiB available required")
    freeze = ROOT / "selection-freeze.json"
    if not freeze.is_file():
        raise ValueError("Training selection is not frozen")
    _, observed = load(SOURCE, "dev")
    alternatives = read_packing("dev", observed)
    wanted = {i for s in (0, 1) for i in sorted(
        (i for i, r in observed.items() if r["stratum"] == s),
        key=lambda i: (key(719, "live-pool", i), i),
    )[:6]}
    rows = [r for r in records("qasper", "dev") if r.id in wanted]
    assert len(rows) == 12 and len({r.source_document_id for r in rows}) == 12
    count, tokenizer_hash = local_tokenizer()
    embed, setup, _, loaded = local_embedder()
    contract = dict(cohort=sorted(wanted), freeze=file_digest(freeze),
                    amendment=file_digest(DESIGN), model=setup, tokenizer=tokenizer_hash,
                    packing=file_digest(ROOT/"dev-packing.sqlite3"), code=file_digest(Path(__file__)))
    combos = tuple(product(("S", "E", "C", "H"), (False, True), PACKERS))
    def order(item, rep):
        return sorted(combos, key=lambda c: (key(719, "live-order", item, rep, *c), c))

    with closing(sqlite3.connect(ROOT/"live-timing.sqlite3")) as db:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS plan (id INTEGER PRIMARY KEY CHECK(id=0),body TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS papers (id TEXT PRIMARY KEY,body TEXT)")
            db.execute("INSERT OR IGNORE INTO plan VALUES(0,?)", (canonical(contract),))
        if db.execute("SELECT body FROM plan WHERE id=0").fetchone() != (canonical(contract),):
            raise ValueError("Live timer checkpoint contract differs")
        done = {i for i, in db.execute("SELECT id FROM papers")}
        for row in rows:
            if row.id in done:
                continue
            req = request(row)
            init = perf_counter_ns()
            with TemporaryDirectory(prefix="phase4b-live-", dir=ROOT) as scratch:
                root = Path(scratch)
                with persistent_chroma(root/"chroma", root) as client:
                    engine = Engine(req, None)
                    engine.dense = ScopedChroma(client, engine.documents, embed)
                    setup_ns = perf_counter_ns()-init
                    for action, reuse, packer in order(row.id, 0):
                        execute(req, engine, action, reuse, packer, count)
                    trials = []
                    for rep in (1, 2):
                        for slot, (action, reuse, packer) in enumerate(order(row.id, rep), 1):
                            report = execute(req, engine, action, reuse, packer, count)
                            ref = observed[row.id]["actions"][action]
                            packed = alternatives[row.id][packer][action]
                            if (list(report["ranked"]) != ref["rank"] or list(report["packed"]) != packed["ids"]
                                    or report["tokens"] != packed["tokens"] or report["rows"] != ref["rows"]
                                    or report["starts"] != ref["starts"]-report["views"]):
                                raise RuntimeError(f"Live action differs from replay {row.id}/{action}/{packer}")
                            report.update(repetition=rep, order=slot)
                            trials.append(report)
            with db:
                db.execute("INSERT INTO papers VALUES(?,?)",
                           (row.id, canonical(dict(doc=row.source_document_id, setup_ns=setup_ns, trials=trials))))
            done.add(row.id)
            print(f"live: {len(done)}/12 committed papers", flush=True)
        assert done == wanted and db.execute("PRAGMA quick_check").fetchone()==("ok",)
    path = ROOT/"live-runtime.json"
    if not path.exists():
        path.write_text(json.dumps(dict(seconds=perf_counter()-started, model_load_s=loaded,
            peak_working_set_bytes=process_memory().peak, available_start_bytes=memory.available,
            papers=len(done), plan=contract), indent=2), encoding="utf-8")


if __name__ == "__main__":
    live()
