"""Versioned export and SQLite backup operations with provenance validation."""

import csv
from io import StringIO
import json
from pathlib import Path
import sqlite3
from contextlib import closing

from .db import Store, active_round, event, settings, utc_stamp
from .schema import DIMENSIONS, digest, hash_value, json_text

VERSION = "human-portal-export-v1"


def export_payload(db):
    study = active_round(db)
    fields = []
    query = """SELECT j.*,u.qid,u.qversion,u.eversion,u.provenance,r.state,
        (SELECT id FROM adjudications a WHERE a.round=j.round AND a.unit=j.unit ORDER BY created DESC,rowid DESC LIMIT 1) latest
        FROM judgments j JOIN units u ON j.unit=u.id JOIN reviewers r ON r.id=j.reviewer
        WHERE j.round=? ORDER BY j.submitted,j.id"""
    for row in db.execute(query, (study["id"],)):
        for dimension, judgment in json.loads(row["answers"]).items():
            meta = json.loads(row["provenance"])
            fields.append({"review_unit_id": row["unit"], "question_id": row["qid"], "question_version": row["qversion"],
                           "evidence_version": row["eversion"], "reviewer_id": row["reviewer"],
                           "qualification_type": "expert" if row["role"] == "expert" else
                           "qualified_student" if row["purpose"] in {"research","qc"} else "student_calibration",
                           "evaluation_dimension": dimension, "judgment": judgment, "rationale": row["rationale"],
                           "submitted_utc": utc_stamp(row["submitted"]), "duration_seconds": row["duration"],
                           "quality_control_status": row["purpose"], "qc_or_calibration_score": row["score"],
                           "adjudication_status": "adjudicated" if row["latest"] else "unadjudicated",
                           "reviewer_state": row["state"], "source_artifact_sha256": meta["artifact_sha256"],
                           "source_seal_sha256": meta.get("seal_sha256"), "judgment_id": row["id"]})
    decisions = [dict(row) for row in db.execute("SELECT * FROM adjudications WHERE round=? ORDER BY created,rowid", (study["id"],))]
    result = {"schema": VERSION, "mode": settings(db, "mode"), "round": study["id"],
              "rows": fields, "adjudications": decisions}
    return {**result, "sha256": digest(result)}


def csv_bytes(payload):
    buffer = StringIO(newline="")
    fields = list(payload["rows"][0]) if payload["rows"] else [
        "review_unit_id", "question_id", "question_version", "evidence_version", "reviewer_id", "qualification_type",
        "evaluation_dimension", "judgment", "rationale", "submitted_utc", "duration_seconds", "quality_control_status",
        "qc_or_calibration_score", "adjudication_status", "reviewer_state", "source_artifact_sha256",
        "source_seal_sha256", "judgment_id"]
    writer = csv.DictWriter(buffer, fieldnames=["export_schema", "export_sha256", *fields])
    writer.writeheader()
    for entry in payload["rows"]:
        safe = {key: "'" + value if isinstance(value,str) and value.lstrip().startswith(("=","+","-","@")) else value
                for key,value in entry.items()}
        writer.writerow({"export_schema": VERSION, "export_sha256": payload["sha256"], **safe})
    return buffer.getvalue().encode("utf-8-sig")


def validate_export(store, export):
    if export.get("schema") != VERSION:
        raise ValueError("Unknown export schema.")
    expected = digest({k: v for k, v in export.items() if k != "sha256"})
    if expected != export.get("sha256"):
        raise ValueError("Export checksum mismatch.")
    with store.db() as db:
        if export["mode"] != settings(db, "mode"):
            raise ValueError("Research and synthetic exports cannot be mixed.")
        expected_round = active_round(db)["id"]
        if export["round"] != expected_round:
            raise ValueError("The export is not from the currently bound evaluation session.")
        trusted = export_payload(db)
        if export != trusted:
            raise ValueError("An export record, role, judgment, or exact version differs from its local ledger.")
        identifiers = set()
        for row in export["rows"]:
            key = row["judgment_id"], row["evaluation_dimension"]
            dimension = row["evaluation_dimension"]
            if key in identifiers or dimension not in DIMENSIONS:
                raise ValueError("Duplicate or invalid export judgment dimension.")
            identifiers.add(key)
            hash_value(row["evidence_version"], "evidence version")
            hash_value(row["source_artifact_sha256"], "source artifact hash")
    return export


def backup_database(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    if not source.is_file():
        raise ValueError("The source database does not exist.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb"):
        pass
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
        with closing(sqlite3.connect(target)) as backup:
            original.backup(backup)
            if backup.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise ValueError("SQLite integrity check failed.")
            schema = {row[0] for row in backup.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"settings", "rounds", "units", "judgments"} <= schema:
                raise ValueError("The backup is not a portal database.")
    return target


def restore_database(source, target):
    target = backup_database(source, target)
    with Store(target).db(True) as db:
        db.execute("DELETE FROM sessions")
        db.execute("UPDATE rounds SET state='paused' WHERE state='open'")
        event(db, "database_restored", "administrator")
    return target
