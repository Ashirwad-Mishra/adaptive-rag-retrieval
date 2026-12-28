"""Simple reviewer entry, single-use offers and the survey response ledger."""

from collections import Counter, defaultdict
import csv
from io import StringIO
import json
import re

from .db import (PortalError, credential_record, identifier, now,
                 password_matches, require_reviewer, secret_hash, settings, utc_stamp)
from .identities import account_name
from .schema import LABELS, checked_judgments, digest, display_dimensions, json_text, plain


SCHEMA = """
CREATE TABLE IF NOT EXISTS survey_offers (
 id TEXT PRIMARY KEY, unit TEXT NOT NULL REFERENCES units(id), version TEXT NOT NULL,
 audience TEXT NOT NULL, notice TEXT NOT NULL, expires INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS survey_offer_expiry ON survey_offers(expires);
CREATE TABLE IF NOT EXISTS survey_current (
 session TEXT PRIMARY KEY REFERENCES sessions(token_hash) ON DELETE CASCADE,
 offer TEXT REFERENCES survey_offers(id) ON DELETE SET NULL);
CREATE TABLE IF NOT EXISTS survey_responses (
 id TEXT PRIMARY KEY, unit TEXT NOT NULL REFERENCES units(id), version TEXT NOT NULL,
 question_id TEXT NOT NULL, systems TEXT NOT NULL, category TEXT NOT NULL,
 answers TEXT NOT NULL, comment TEXT NOT NULL, submitted INTEGER NOT NULL,
 audience TEXT NOT NULL, notice TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS survey_unit_responses ON survey_responses(unit,version,audience);
CREATE TABLE IF NOT EXISTS survey_reviewers (
 reviewer TEXT PRIMARY KEY REFERENCES reviewers(id));
"""
NOTICE = (
    "Taking part is voluntary. You can skip any question or leave at any time. "
    "Your name and PIN let you resume your progress. Results use a reviewer ID."
)
ANSWER_UNITS = """
    SELECT u.* FROM units u
    WHERE u.restricted=0 AND u.kind='answer'
        AND json_extract(u.content,'$.answer.status') IN ('answered','partially_answered','abstained')
"""
SYSTEMS_WARNING = "A shared output can map to more than one system. Per-system counts include each mapped system."
# The sealed set of all 13 previously shareable pilot questions, evidence and answers.
PREPARED_PILOT_DIGEST = "e119694a3ddbc0c8c5593d60bf47820de223056a52626317f0ca4a25001e7ad2"
NOTICE_HASH = digest(NOTICE)
SESSION_LIFETIME = 30 * 86400
QUESTIONS = ("entailment", "completeness", "unsupported_claims", "sufficiency", "answer_clarity", "abstention")


def initialize_survey(store):
    with store.db() as db:
        db.executescript(SCHEMA)
    with store.db(True) as db:
        for table in ("survey_offers", "survey_responses"):
            if "reviewer" not in {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}:
                db.execute(f"ALTER TABLE {table} ADD COLUMN reviewer TEXT REFERENCES reviewers(id)")
        for table in ("survey_reviewers", "survey_responses"):
            if "experience" not in {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}:
                db.execute(f"ALTER TABLE {table} ADD COLUMN experience TEXT")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS survey_one_review_per_version
            ON survey_responses(reviewer,unit,version) WHERE reviewer IS NOT NULL""")


def account_rows(db, key):
    return db.execute("""SELECT r.id,r.role,r.state,a.pin_record FROM reviewer_logins a
        JOIN reviewers r ON r.id=a.reviewer WHERE a.name_key=? ORDER BY r.id""", (key,)).fetchall()


def enter(store, name, pin, experience, with_item=False):
    display, key = account_name(name)
    if not isinstance(pin, str) or re.fullmatch("[0-9]{6}", pin) is None:
        raise ValueError("Enter a six-digit numeric PIN.")
    experience = plain(experience, 160, "EXP").strip()
    with store.db() as db:
        rows = account_rows(db, key)
    match = next((row for row in rows if password_matches(pin, row["pin_record"])), None)
    if match is None and len(rows) >= 20:
        raise PortalError(409, "Use your full name to distinguish your account.")
    pin_record = credential_record(pin) if match is None else None
    with store.db(True) as db:
        if account_rows(db, key) != rows:
            raise PortalError(409, "The account just changed. Choose Continue again.")
        if match is not None and match["state"] != "active":
            raise PortalError(403, "This reviewer account is inactive.")
        role = match["role"] if match is not None else "student"
        if match is None:
            reviewer = identifier()
            db.execute("INSERT INTO reviewers(id,code_hash,role,created) VALUES(?,?,?,?)",
                       (reviewer, secret_hash(identifier()), role, now()))
            db.execute("INSERT INTO reviewer_logins VALUES(?,?,?,?)", (reviewer, display, key, pin_record))
        else:
            reviewer = match["id"]
        db.execute("""INSERT INTO survey_reviewers(reviewer,experience) VALUES(?,?)
            ON CONFLICT(reviewer) DO UPDATE SET experience=excluded.experience""", (reviewer, experience))
        token, identity = store.new_session(db, reviewer, role, SESSION_LIFETIME)
        if with_item:
            assign(db, reviewer, session=secret_hash(token))
        return token, identity


def system_ids(row):
    meta = json.loads(row["provenance"])
    origin = meta.get("origin")
    values = meta.get("system_ids")
    if not isinstance(values, list):
        jobs = meta.get("mapped_jobs")
        values = [job.get("system") for job in jobs if isinstance(job, dict)] if isinstance(jobs, list) else []
    if not values:
        origin = origin if isinstance(origin, dict) else {}
        system = meta.get("system_id") or origin.get("system_id") or origin.get("system")
        values = [system] if system else []
    return sorted({value for value in values if isinstance(value, str) and value.strip()})


def eligible(row):
    meta = json.loads(row["provenance"])
    origin = meta.get("origin")
    prepared = (row["partition"] == "demo" or meta["artifact_sha256"] == PREPARED_PILOT_DIGEST
                or (isinstance(origin, dict) and origin.get("validation_shareable") is True))
    return prepared and bool(system_ids(row))


def public_item(row):
    content = json.loads(row["content"])
    return {"question": content["question"], "evidence": content["evidence"], "answer": content["answer"],
            "dimensions": display_dimensions(QUESTIONS)}


def resume_offer(db, reviewer, ticket):
    pending = db.execute("""SELECT o.unit,o.version FROM survey_offers o
        WHERE o.id=? AND o.reviewer=? AND o.notice=?
          AND NOT EXISTS (SELECT 1 FROM survey_responses r
                          WHERE r.reviewer=o.reviewer AND r.unit=o.unit AND r.version=o.version)""",
                         (ticket, reviewer, NOTICE_HASH)).fetchone()
    if pending:
        row = db.execute(ANSWER_UNITS + " AND u.id=? AND u.eversion=?",
                         (pending["unit"], pending["version"])).fetchone()
        if row and eligible(row):
            return {"submission_id": ticket, **public_item(row)}
    return None


def current_offer(db, reviewer, session):
    current = db.execute("SELECT offer FROM survey_current WHERE session=?", (session,)).fetchone()
    if current is None:
        return {"ready": False, "item": None}
    if current["offer"] is None:
        return {"ready": True, "item": None}
    item = resume_offer(db, reviewer, current["offer"])
    return {"ready": item is not None, "item": item}


def remember_offer(db, session, ticket):
    if session:
        db.execute("""INSERT INTO survey_current VALUES(?,?)
            ON CONFLICT(session) DO UPDATE SET offer=excluded.offer""", (session, ticket))


def offer(store, reviewer, role, previous, resume="", session=""):
    with store.db(True) as db:
        require_reviewer(db, reviewer, role)
        return assign(db, reviewer, previous, resume, session)


def assign(db, reviewer, previous="", resume="", session=""):
    if session:
        current = current_offer(db, reviewer, session)["item"]
        if current and current["submission_id"] != previous:
            return {"item": current}
    last = db.execute("SELECT unit FROM survey_offers WHERE id=? AND reviewer=?", (previous, reviewer)).fetchone()
    if last:
        db.execute("DELETE FROM survey_offers WHERE id=? AND reviewer=?", (previous, reviewer))
    reviewed = {(row["unit"], row["version"]) for row in db.execute(
        "SELECT unit,version FROM survey_responses WHERE reviewer=?", (reviewer,))}
    if resume:
        item = resume_offer(db, reviewer, resume)
        if item:
            remember_offer(db, session, resume)
            return {"item": item}
    counts = dict(db.execute("SELECT unit,COUNT(*) FROM survey_responses GROUP BY unit").fetchall())
    available = [row for row in db.execute(ANSWER_UNITS + " ORDER BY random()")
                 if eligible(row) and (row["id"], row["eversion"]) not in reviewed
                 and (not last or last["unit"] != row["id"])]
    if not available:
        remember_offer(db, session, None)
        return {"item": None}
    row = min(available, key=lambda item: counts.get(item["id"], 0))
    ticket = identifier()
    db.execute("""INSERT INTO survey_offers(id,unit,version,audience,notice,expires,reviewer)
        VALUES(?,?,?,?,?,0,?)""", (ticket, row["id"], row["eversion"], "reviewer", NOTICE_HASH, reviewer))
    remember_offer(db, session, ticket)
    return {"item": {"submission_id": ticket, **public_item(row)}}


def submit(store, reviewer, role, ticket, answers, comment, session=""):
    plain(ticket, 80, "submission ID")
    plain(comment, 2000, "comment", optional=True)
    answers = json_text(checked_judgments(answers, QUESTIONS))
    with store.db(True) as db:
        require_reviewer(db, reviewer, role)
        previous = db.execute("SELECT reviewer,audience,answers,comment FROM survey_responses WHERE id=?", (ticket,)).fetchone()
        if previous:
            if previous["reviewer"] != reviewer:
                raise PortalError(404, "Survey item not found.")
            if (previous["answers"], previous["comment"]) != (answers, comment):
                raise PortalError(409, "This submission has already been recorded.")
            if session:
                assign(db, reviewer, session=session)
            return {"submitted": True, "already_submitted": True}
        pending = db.execute("SELECT * FROM survey_offers WHERE id=? AND reviewer=?", (ticket, reviewer)).fetchone()
        if not pending or pending["notice"] != NOTICE_HASH:
            raise PortalError(409, "This item is no longer available. Load another item.")
        row = db.execute(ANSWER_UNITS + " AND u.id=?", (pending["unit"],)).fetchone()
        if not row or row["eversion"] != pending["version"] or not eligible(row):
            raise PortalError(409, "This item is no longer available. Load another item.")
        experience = db.execute("SELECT experience FROM survey_reviewers WHERE reviewer=?", (reviewer,)).fetchone()[0]
        inserted = db.execute("""INSERT INTO survey_responses
            (id,unit,version,question_id,systems,category,answers,comment,submitted,audience,notice,reviewer,experience)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(reviewer,unit,version) WHERE reviewer IS NOT NULL DO NOTHING""",
                   (ticket, row["id"], row["eversion"], row["qid"], json_text(system_ids(row)), row["category"],
                    answers, comment, now(), "reviewer", pending["notice"], reviewer, experience)).rowcount
        db.execute("DELETE FROM survey_offers WHERE id=?", (ticket,))
        if session:
            assign(db, reviewer, session=session)
        return {"submitted": True, "already_submitted": not bool(inserted)}


def payload(db):
    records = []
    for row in db.execute("SELECT * FROM survey_responses ORDER BY submitted,id"):
        records.append({"submission_id": row["id"], "evaluation_unit_id": row["unit"],
                        "unit_version": row["version"], "question_id": row["question_id"],
                        "system_ids": json.loads(row["systems"]), "evaluation_category": row["category"],
                        "answers": json.loads(row["answers"]), "comment": row["comment"],
                        "submitted_utc": utc_stamp(row["submitted"]), "survey_category": row["audience"],
                        "reviewer_id": row["reviewer"], "experience": row["experience"],
                        "notice_sha256": row["notice"]})
    return {"schema": "rag-validation-survey-v3", "mode": settings(db, "mode"), "responses": records}


def survey_csv(data):
    fields = ("submission_id", "reviewer_id", "experience", "evaluation_unit_id", "unit_version", "question_id", "system_ids",
              "evaluation_category", "answers", "comment", "submitted_utc", "survey_category", "notice_sha256")
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=["mode", *fields])
    writer.writeheader()
    for record in data["responses"]:
        values = {**record, "system_ids": json_text(record["system_ids"]), "answers": json_text(record["answers"])}
        for key, value in values.items():
            if isinstance(value, str) and (value.startswith(("\t", "\r")) or value.lstrip().startswith(("=", "+", "-", "@"))):
                values[key] = "'" + value
        writer.writerow({"mode": data["mode"], **values})
    return buffer.getvalue().encode("utf-8-sig")


def results(db):
    data = payload(db)["responses"]
    question_counts = Counter(row["question_id"] for row in data)
    system_counts = Counter(system for row in data for system in row["system_ids"])
    distributions = defaultdict(Counter)
    system_ratings = defaultdict(lambda: defaultdict(Counter))
    for row in data:
        for field, value in row["answers"].items():
            distributions[field][value] += 1
            for system in row["system_ids"]:
                system_ratings[system][field][LABELS.get(value, value)] += 1
    scales = {
        "sufficiency": ("insufficient", "partial", "sufficient"),
        "entailment": ("none", "some", "all"),
        "completeness": ("incomplete", "partial", "complete"),
        "answer_clarity": ("unclear", "partly", "clear"),
        "technical": ("incorrect", "partly_correct", "correct"),
    }
    averages = {}
    for field, scale in scales.items():
        tally = distributions.get(field, {})
        scored = sum(tally.get(value, 0) for value in scale)
        if scored:
            averages[field] = sum(rating * tally.get(value, 0) for rating, value in enumerate(scale, 1)) / scored
    reviewers = [dict(row) for row in db.execute("""SELECT reviewer AS reviewer_id, experience
        FROM survey_reviewers ORDER BY reviewer""")]
    return {"total": len(data), "evaluated_questions": len(question_counts), "by_question": dict(question_counts),
            "reviewers": reviewers, "system_ratings": system_ratings,
            "by_system": dict(system_counts), "averages": averages,
            "ratings": {field: {LABELS.get(value, value): count for value, count in values.items()}
                        for field, values in distributions.items()},
            "responses": list(reversed(data)), "systems_note": SYSTEMS_WARNING}
