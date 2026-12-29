"""Repack sealed ranking observations with no backend calls or test reads."""

import argparse
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from time import perf_counter, perf_counter_ns, process_time_ns

from app.benchmark_data.embeddings_local import REVISION
from app.research2_benchmarks.datasets import records
from app.research2_benchmarks.integrity import digest as file_digest
from app.research2_benchmarks.windows_memory import process_memory
from app.research2_controller.run import canonical
from app.research2_development.collect import evidence_metrics
from app.research2_development.replay import load

from .packing import PACKERS, Passage, pack

SOURCE = Path("data/research-2/phase-4")
ROOT = Path("data/research-2/phase-4b")
DESIGN = Path("docs/research-2/phase-4b/protocol-amendment.md")
CAP = 640
ACTIONS = ("S", "E", "C", "H", "B", "D", "F")


def local_tokenizer():
    from huggingface_hub.constants import HF_HUB_CACHE
    from tokenizers import Tokenizer
    path = (Path(HF_HUB_CACHE) / "models--sentence-transformers--all-MiniLM-L6-v2"
            / "snapshots" / REVISION / "tokenizer.json")
    tokenizer = Tokenizer.from_file(str(path))
    tokenizer.no_truncation()
    tokenizer.no_padding()
    return lambda s: len(tokenizer.encode(s, add_special_tokens=True).ids), file_digest(path)


def repack(partition):
    if partition not in {"train", "dev"}:
        raise ValueError("Unsupported partition")
    started = perf_counter()
    if partition == "dev" and not (ROOT / "selection-freeze.json").is_file():
        raise ValueError("Freeze the training selection before the official development cohort")
    freeze = file_digest(ROOT / "selection-freeze.json") if partition == "dev" else None
    _, frozen = load(SOURCE, partition)
    count, tokenizer = local_tokenizer()
    from . import packing
    manifest = dict(partition=partition, freeze=freeze, source=file_digest(SOURCE / f"{partition}.sqlite3"),
                    design=file_digest(DESIGN), cap=CAP, tokenizer=tokenizer,
                    packing=file_digest(Path(packing.__file__)), collector=file_digest(Path(__file__)))
    with closing(sqlite3.connect(ROOT / f"{partition}-packing.sqlite3")) as db:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS meta (id INTEGER PRIMARY KEY CHECK(id=0), body TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS packing (id TEXT PRIMARY KEY, body TEXT)")
            db.execute("INSERT OR IGNORE INTO meta VALUES(0,?)", (canonical(manifest),))
        if db.execute("SELECT body FROM meta WHERE id=0").fetchone() != (canonical(manifest),):
            raise ValueError("Packing checkpoint inputs change")
        done = {i for i, in db.execute("SELECT id FROM packing")}
        for row in records("qasper", partition):
            if row.id not in frozen or row.id in done:
                continue
            source = frozen[row.id]
            if row.source_document_id != source["doc"]:
                raise ValueError("Frozen paper identity mismatch")
            texts = {u.id: u.text for u in row.units}
            out = defaultdict(dict)
            for a in ACTIONS:
                entry = source["actions"][a]
                ranked = tuple(Passage(uid, texts[uid]) for uid in entry["rank"])
                for mode in PACKERS:
                    before, cpu = perf_counter_ns(), process_time_ns()
                    ids, tokens, attempts = pack(row.query, ranked, count, CAP, mode)
                    wall_time, cpu_time = perf_counter_ns() - before, process_time_ns() - cpu
                    if mode == "rank" and (list(ids), tokens) != (
                        entry["packed"]["640"]["ids"], entry["packed"]["640"]["tokens"]
                    ):
                        raise ValueError(f"Baseline serialization differs for {row.id}/{a}")
                    quality = evidence_metrics(entry["rank"], ids, row.evidence_groups)
                    out[mode][a] = dict(ids=ids, tokens=tokens, serializations=attempts,
                                        pack_ns=wall_time, cpu_ns=cpu_time, **quality)
            with db:
                db.execute("INSERT INTO packing VALUES(?,?)", (row.id, canonical(out)))
            done.add(row.id)
            if len(done) % 48 == 0:
                print(f"{partition} repacking: {len(done)}/{len(frozen)}", flush=True)
        if done != frozen.keys() or db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Packing checkpoint coverage or integrity failure")
    receipt = ROOT / f"{partition}-packing-runtime.json"
    if not receipt.exists():
        receipt.write_text(json.dumps(dict(seconds=perf_counter()-started,
            peak_working_set_bytes=process_memory().peak, rows=len(done), plan=manifest), indent=2),
            encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("partition", choices=("train", "dev"))
    repack(parser.parse_args().partition)
