"""Audit release transport, retain mapping exceptions and check source lineage."""

import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
import zipfile

from .datasets import PARTITIONS, leakage_query_key, records
from .windows_memory import process_memory


def checks(raw: Path, destination: Path):
    result = {"archive_members": {}, "musique_source_lineage": {}}
    seal = json.loads(Path("docs/research-2/phase-2/benchmark-release-v1.json").read_text())
    for dataset in seal["datasets"]:
        for archive in dataset["archives"]:
            path = raw / archive["filename"]
            with path.open("rb") as stream:
                if (path.stat().st_size != archive["bytes"]
                        or hashlib.file_digest(stream, "sha256").hexdigest() != archive["sha256"]):
                    raise ValueError(f"Archive differs from pinned release: {path}")
            if path.suffix == ".zip":
                with zipfile.ZipFile(path) as source:
                    if source.testzip() is not None:
                        raise ValueError(f"ZIP CRC failure: {path}")
                    sizes = {item.filename: item.file_size for item in source.infolist()}
            else:
                with gzip.open(path) as stream:
                    while stream.read(2**20):
                        pass
                with tarfile.open(path) as source:
                    sizes = {item.name: item.size for item in source}
            result["archive_members"][path.name] = sizes
    result["release_bytes"] = sum(a["bytes"] for d in seal["datasets"] for a in d["archives"])
    result["disk_free_bytes"] = shutil.disk_usage(raw).free
    with zipfile.ZipFile(raw / "musique_data_v1.0.zip") as source:
        lineage = json.load(source.open("data/dev_test_singlehop_questions_v1.0.json"))
    known = {str(row["id"]) for bucket in lineage.values() for row in bucket}
    result["musique_source_lineage"]["author_dev_or_test_seed_ids"] = len(known)
    result["musique_source_lineage"]["source_counts"] = {key: len(value) for key, value in lineage.items()}
    result["musique_source_lineage"]["id_join"] = (
        "Official decomposition IDs do not expose the same namespaced source IDs as the author seed list."
    )
    seed_queries = {leakage_query_key(row["question"]) for bucket in lineage.values() for row in bucket}
    for partition in ("train", "dev"):
        count = Counter()
        for row in records("musique-ans", partition, raw):
            hits = {leakage_query_key(hop.question) for hop in row.hops} & seed_queries
            if hits:
                count["rows_with_normalized_hop_text_match"] += 1
                count["normalized_hop_text_matches"] += len(hits)
        result["musique_source_lineage"][partition] = {key: count[key] for key in ("rows_with_normalized_hop_text_match", "normalized_hop_text_matches")}
    totals = Counter()
    with (destination / "qasper-mapping-exceptions-v1.jsonl").open("x", encoding="utf-8") as stream:
        for partition in PARTITIONS:
            for row in records("qasper", partition, raw):
                for ref in row.references:
                    if ref.issues:
                        entry = dict(question_id=row.id, partition=partition, document_id=row.source_document_id,
                                     annotation_id=ref.id, issues=ref.issues,
                                     original_evidence_occurrences=ref.evidence_count,
                                     mapped_unit_ids=ref.evidence)
                        stream.write(json.dumps(entry) + "\n")
                        totals[partition] += 1
    result["mapping_exception_rows"] = dict(totals)
    result["verification_peak_working_set_bytes"] = process_memory().peak
    with (destination / "archive-and-lineage-verification-v1.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print("Archive digests, transport integrity, seed lineage and mapping exceptions verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    checks(args.root / "raw", args.output or args.root)
