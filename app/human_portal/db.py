"""SQLite persistence, transactional assignment and immutable evaluations."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
import time

from .schema import ELIGIBILITIES, checked_judgments, digest, json_text, plain

CONSENT = (
    "This research activity is voluntary. Taking part or declining has no effect on grades, attendance, "
    "or academic standing. You will read questions and passages and record judgments. The portal stores "
    "a reviewer code identifier, judgments and timing on the researcher’s computer. Do not include names "
    "or personal details. You can withdraw using the portal. Contact the study administrator for the "
    "institutional retention and withdrawal policy before you agree."
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rounds (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, state TEXT NOT NULL, ethics TEXT NOT NULL DEFAULT '',
 consent TEXT NOT NULL, threshold REAL NOT NULL, calibration_n INTEGER NOT NULL,
 replicas INTEGER NOT NULL, workload INTEGER NOT NULL, qc_every INTEGER NOT NULL,
 lease_seconds INTEGER NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS reviewers (
 id TEXT PRIMARY KEY, code_hash TEXT NOT NULL UNIQUE, role TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'active', created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
 token_hash TEXT PRIMARY KEY, reviewer TEXT NOT NULL, role TEXT NOT NULL,
 csrf TEXT NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS consents (
 reviewer TEXT NOT NULL, round TEXT NOT NULL, notice_hash TEXT NOT NULL, signed_at INTEGER NOT NULL,
 PRIMARY KEY(reviewer,round,notice_hash));
CREATE TABLE IF NOT EXISTS units (
 id TEXT PRIMARY KEY, kind TEXT NOT NULL, qid TEXT NOT NULL, qversion TEXT NOT NULL,
 eversion TEXT NOT NULL, partition TEXT NOT NULL, category TEXT NOT NULL, domain TEXT NOT NULL,
 difficulty TEXT NOT NULL, restricted INTEGER NOT NULL, expert_locked INTEGER NOT NULL,
 content TEXT NOT NULL, provenance TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS approvals (
 unit TEXT PRIMARY KEY REFERENCES units(id), eligibility TEXT NOT NULL, share INTEGER NOT NULL,
 purpose TEXT NOT NULL, key_json TEXT, notes TEXT NOT NULL, updated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS assignments (
 id TEXT PRIMARY KEY, round TEXT NOT NULL REFERENCES rounds(id), unit TEXT NOT NULL REFERENCES units(id),
 reviewer TEXT NOT NULL REFERENCES reviewers(id), purpose TEXT NOT NULL, state TEXT NOT NULL,
 dims TEXT NOT NULL, version TEXT NOT NULL, created INTEGER NOT NULL, touched INTEGER NOT NULL,
 expires INTEGER NOT NULL, draft TEXT, key_snapshot TEXT, UNIQUE(round,unit,reviewer));
CREATE INDEX IF NOT EXISTS assignment_unit ON assignments(round,unit,state,purpose);
CREATE INDEX IF NOT EXISTS assignment_reviewer ON assignments(round,reviewer,state);
CREATE TABLE IF NOT EXISTS judgments (
 id TEXT PRIMARY KEY REFERENCES assignments(id), round TEXT NOT NULL, unit TEXT NOT NULL,
 reviewer TEXT NOT NULL, role TEXT NOT NULL, purpose TEXT NOT NULL, answers TEXT NOT NULL,
 rationale TEXT NOT NULL, submitted INTEGER NOT NULL, duration INTEGER NOT NULL, score REAL);
CREATE TABLE IF NOT EXISTS adjudications (
 id TEXT PRIMARY KEY, round TEXT NOT NULL, unit TEXT NOT NULL, reviewer TEXT NOT NULL,
 decision TEXT NOT NULL, rationale TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS audit_queue (
 round TEXT NOT NULL, unit TEXT NOT NULL, chosen INTEGER NOT NULL, seed INTEGER NOT NULL,
 PRIMARY KEY(round,unit));
CREATE TABLE IF NOT EXISTS events (
 ordinal INTEGER PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL, data TEXT NOT NULL, at INTEGER NOT NULL);
"""


class PortalError(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message
        super().__init__(message)


def now():
    return int(time.time())


def utc_stamp(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat()


def identifier():
    return secrets.token_urlsafe(18)


def secret_hash(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def password_record(password):
    plain(password, 512, "administrator password")
    if len(password) < 12:
        raise ValueError("Use an administrator password of at least 12 characters.")
    salt = secrets.token_hex(24)
    rounds = 600_000
    return json_text({"salt": salt, "rounds": rounds,
                      "hash": hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), rounds).hex()})


def password_matches(password, record):
    data = json.loads(record)
    calculated = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(data["salt"]), data["rounds"]).hex()
    return hmac.compare_digest(calculated, data["hash"])


def event(db, kind, subject, data=None):
    db.execute("INSERT INTO events(kind,subject,data,at) VALUES(?,?,?,?)",
               (kind, subject, json_text(data or {}), now()))


def settings(db, key):
    row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else None


def active_round(db):
    row = db.execute("SELECT * FROM rounds WHERE id=?", (settings(db, "round"),)).fetchone()
    if not row:
        raise PortalError(409, "No evaluation session has been created.")
    return row


def configure_round(db, name, notice=CONSENT, ethics="", replicas=3, workload=15,
                    calibration_n=3, threshold=0.8, qc_every=5, lease_seconds=86400):
    plain(name, 100, "session name")
    plain(notice, 6000, "consent notice")
    plain(ethics, 2000, "institutional confirmation", optional=True)
    if (type(replicas) is not int or not 1 <= replicas <= 12 or type(workload) is not int or not 1 <= workload <= 100
            or type(calibration_n) is not int or not 1 <= calibration_n <= 20
            or type(threshold) not in (float, int) or not 0 < threshold <= 1
            or type(qc_every) is not int or not 0 <= qc_every <= 30
            or type(lease_seconds) is not int or not 300 <= lease_seconds <= 604800):
        raise ValueError("Session settings are outside the supported ranges.")
    prior = settings(db, "round")
    if prior and active_round(db)["state"] == "open":
        raise PortalError(409, "Pause the active session before creating another.")
    rid = identifier()
    db.execute("INSERT INTO rounds VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
               (rid, name, "draft", ethics, notice, threshold, calibration_n, replicas, workload, qc_every, lease_seconds, now()))
    db.execute("INSERT OR REPLACE INTO settings VALUES('round',?)", (rid,))
    event(db, "round_created", rid)
    return rid


class Store:
    def __init__(self, path):
        self.path = Path(path).resolve()

    @contextmanager
    def db(self, write=False):
        connection = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=30000")
        from contextlib import closing
        with closing(connection):
            if write:
                connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
                if write:
                    connection.commit()
            except BaseException:
                if write:
                    connection.rollback()
                raise

    def initialize(self, password, demo=False):
        record = password_record(password)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("xb"):
            pass
        with self.db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
        with self.db(True) as db:
            db.executemany("INSERT INTO settings VALUES(?,?)",
                           (("mode", "demo" if demo else "research"), ("admin", record)))
            configure_round(db, "Synthetic demonstration" if demo else "Research evaluation")

    def issue_code(self, role):
        if role not in ("student", "expert"):
            raise ValueError("Reviewer roles are student or expert.")
        code = secrets.token_urlsafe(24)
        reviewer = identifier()
        with self.db(True) as db:
            db.execute("INSERT INTO reviewers(id,code_hash,role,created) VALUES(?,?,?,?)",
                       (reviewer, secret_hash(code), role, now()))
            event(db, "reviewer_issued", reviewer, {"role": role})
        return {"reviewer_id": reviewer, "role": role, "code": code}

    def login(self, credential, surface, admin=False):
        plain(credential, 512, "credential")
        with self.db() as db:
            if admin:
                if surface != "admin" or not password_matches(credential, settings(db, "admin")):
                    raise PortalError(401, "Invalid credentials.")
                reviewer, role = "administrator", "admin"
            else:
                row = db.execute("SELECT id,role FROM reviewers WHERE code_hash=? AND state='active'",
                                 (secret_hash(credential),)).fetchone()
                expected = "expert" if surface == "admin" else "student"
                if not row or row["role"] != expected:
                    raise PortalError(401, "Invalid reviewer code.")
                reviewer, role = row["id"], row["role"]
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        with self.db(True) as db:
            db.execute("DELETE FROM sessions WHERE expires<?", (now(),))
            db.execute("INSERT INTO sessions VALUES(?,?,?,?,?)", (secret_hash(token), reviewer, role, csrf, now() + 43200))
        return token, {"reviewer": reviewer, "role": role, "csrf": csrf}

    def authentication(self, token):
        with self.db() as db:
            row = db.execute("""SELECT s.* FROM sessions s LEFT JOIN reviewers r ON s.reviewer=r.id
                WHERE s.token_hash=? AND s.expires>? AND (s.role='admin' OR r.state='active')""",
                             (secret_hash(token), now())).fetchone()
        if not row:
            raise PortalError(401, "Sign in to continue.")
        return dict(row)

    def revoke(self, reviewer, withdrawn=False):
        with self.db(True) as db:
            state = "withdrawn" if withdrawn else "revoked"
            if db.execute("UPDATE reviewers SET state=? WHERE id=?", (state, reviewer)).rowcount != 1:
                raise PortalError(404, "Reviewer not found.")
            db.execute("DELETE FROM sessions WHERE reviewer=?", (reviewer,))
            db.execute("UPDATE assignments SET state='expired' WHERE reviewer=? AND state='active'", (reviewer,))
            event(db, state, reviewer)

    def consent(self, reviewer, adult, voluntary, notice_hash):
        if adult is not True or voluntary is not True:
            raise PortalError(403, "Adult eligibility and voluntary consent are required.")
        with self.db(True) as db:
            study = active_round(db)
            if study["state"] != "open" or not study["ethics"]:
                raise PortalError(409, "This evaluation session is not collecting data.")
            if notice_hash != digest(study["consent"]):
                raise PortalError(409, "The consent notice changed. Read the current notice.")
            db.execute("INSERT OR IGNORE INTO consents VALUES(?,?,?,?)",
                       (reviewer, study["id"], notice_hash, now()))

    def change_round_state(self, action):
        if action not in ("open", "paused", "closed"):
            raise ValueError("Unknown session state.")
        with self.db(True) as db:
            study = active_round(db)
            if study["state"] == "closed":
                raise PortalError(409, "Create a new evaluation session after closure.")
            if action == "open":
                if not study["ethics"].strip():
                    raise PortalError(409, "Record the applicable institutional ethics decision first.")
                available = db.execute("""SELECT COUNT(*) FROM approvals a JOIN units u ON u.id=a.unit
                    WHERE a.purpose='calibration' AND a.share=1 AND a.eligibility='non_expert'
                    AND a.key_json IS NOT NULL AND u.restricted=0""").fetchone()[0]
                research = db.execute("""SELECT COUNT(*) FROM approvals a JOIN units u ON u.id=a.unit
                    WHERE a.purpose='research' AND a.share=1 AND a.eligibility='non_expert' AND u.restricted=0""").fetchone()[0]
                if available < study["calibration_n"] or not research:
                    raise PortalError(409, "Approve enough expert-keyed calibration units and at least one research unit.")
            db.execute("UPDATE rounds SET state=? WHERE id=?", (action, study["id"]))
            event(db, "round_" + action, study["id"])

    def approve(self, unit, eligibility, share, purpose, answer_key, notes, key_reviewed):
        from .schema import dimensions
        if eligibility not in ELIGIBILITIES or type(share) is not bool or purpose not in ("research", "calibration", "qc"):
            raise ValueError("Invalid approval values.")
        plain(notes, 2000, "review notes", optional=True)
        if (share or eligibility != "pending") and not notes.strip():
            raise ValueError("Record content and eligibility review provenance.")
        if share and eligibility != "non_expert":
            raise ValueError("Student sharing requires non-expert eligibility.")
        with self.db(True) as db:
            row = db.execute("SELECT * FROM units WHERE id=?", (unit,)).fetchone()
            if not row or row["restricted"]:
                raise PortalError(404, "Review unit is unavailable.")
            if row["expert_locked"] and eligibility == "non_expert":
                raise PortalError(409, "This unit is reserved for expert judgment.")
            if row["kind"] == "calibration" and purpose == "research":
                raise ValueError("Calibration selections stay outside the research task pool.")
            if answer_key is not None:
                if purpose == "research" or key_reviewed is not True or not notes.strip():
                    raise ValueError("An expert-confirmed key and review notes are required.")
                checked_judgments(answer_key, dimensions(json.loads(row["content"]), row["kind"]))
                if "uncertain" in answer_key.values():
                    raise ValueError("Calibration and QC answer keys require definite expert answers.")
            if purpose in ("calibration", "qc") and share and answer_key is None:
                raise ValueError("Approve the expert answer key before sharing this task.")
            if active_round(db)["state"] == "open" and share:
                raise PortalError(409, "Pause the session before approving student content.")
            current = db.execute("SELECT key_json,purpose FROM approvals WHERE unit=?", (unit,)).fetchone()
            serialized = json_text(answer_key) if answer_key is not None else None
            if current and (current["key_json"], current["purpose"]) != (serialized, purpose):
                used = db.execute("SELECT 1 FROM judgments WHERE unit=? LIMIT 1", (unit,)).fetchone()
                if used:
                    raise PortalError(409, "A used review purpose or key is immutable. Import a new version.")
            db.execute("INSERT OR REPLACE INTO approvals VALUES(?,?,?,?,?,?,?)",
                       (unit, eligibility, int(share), purpose, serialized, notes, now()))
            if not share:
                db.execute("UPDATE assignments SET state='expired' WHERE unit=? AND state='active' AND purpose<>'expert'", (unit,))
            event(db, "unit_approval", unit, {"eligibility": eligibility, "share": share, "purpose": purpose})
