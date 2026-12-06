"""Durable, fail-closed checkpoints for budgeted provider work."""

from contextlib import contextmanager
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sqlite3
from time import perf_counter_ns
from typing import Protocol

from app.benchmark_data.identifiers import fingerprint
from app.generation.structured import estimate_tokens


@dataclass(frozen=True)
class ModelSettings:
    model: str
    revision: str
    temperature: float
    max_output_tokens: int
    seed: int | None

    def __post_init__(self):
        if (not self.model or not self.revision or not 0 <= self.temperature <= 2
                or type(self.max_output_tokens) is not int or self.max_output_tokens <= 0
                or (self.seed is not None and type(self.seed) is not int)):
            raise ValueError("Invalid explicit provider model settings")


@dataclass(frozen=True)
class Reply:
    text: str
    reported_input_tokens: int | None = None
    reported_output_tokens: int | None = None
    provider_request_id: str | None = None

    def __post_init__(self):
        if not isinstance(self.text, str):
            raise ValueError("Provider reply must have text")
        if any(tokens is not None and (type(tokens) is not int or tokens < 0)
               for tokens in (self.reported_input_tokens, self.reported_output_tokens)):
            raise ValueError("Invalid provider-reported token count")


@dataclass(frozen=True)
class Budget:
    total: int
    assessment: int
    generation: int

    def __post_init__(self):
        if any(type(value) is not int or value < 0 for value in (self.total, self.assessment, self.generation)):
            raise ValueError("Budgets require nonnegative integer counts")


class Transport(Protocol):
    """Caller-supplied adapter, with SDK retries disabled and no hidden multiplexing."""

    adapter_id: str

    def send(self, prompt: str, settings: ModelSettings, request_fingerprint: str) -> Reply: ...


class DefinitelyNotSent(Exception):
    """Adapter certifies failure occurred before any external request could be sent."""


class CheckpointBlocked(RuntimeError):
    pass


class ProviderCheckpoint:
    def __init__(self, db: sqlite3.Connection, study_fingerprint: str, budget: Budget, adapter_id: str):
        self.db = db
        self.budget = budget
        self.adapter_id = adapter_id
        manifest = fingerprint([study_fingerprint, asdict(budget), adapter_id])
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS identity (id INTEGER PRIMARY KEY CHECK(id=1), sha TEXT)")
            db.execute("INSERT OR IGNORE INTO identity VALUES(1,?)", (manifest,))
            db.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS slots (id TEXT PRIMARY KEY, request_sha TEXT NOT NULL,
                         stage TEXT NOT NULL, status TEXT NOT NULL, result TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS attempts (id INTEGER PRIMARY KEY, slot TEXT NOT NULL,
                         stage TEXT NOT NULL, status TEXT NOT NULL, dispatch INTEGER, error TEXT)""")
            db.execute("CREATE TABLE IF NOT EXISTS retries (slot TEXT NOT NULL, reason TEXT NOT NULL)")
        if db.execute("SELECT sha FROM identity WHERE id=1").fetchone() != (manifest,):
            raise ValueError("Checkpoint belongs to different study parameters or budgets")

    @contextmanager
    def lock(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def job(self, key: str) -> dict | None:
        item = self.db.execute("SELECT payload FROM jobs WHERE id=?", (key,)).fetchone()
        return json.loads(item[0]) if item else None

    def save_job(self, key: str, value: dict) -> None:
        payload = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
        with self.lock():
            prior = self.job(key)
            if prior is not None and prior != json.loads(payload):
                raise ValueError("Completed job would change")
            self.db.execute("INSERT OR IGNORE INTO jobs VALUES(?,?)", (key, payload))

    def allow_retry(self, slot: str, reason: str) -> None:
        """Only a certified pre-dispatch failure is eligible for explicit retry."""
        if not reason.strip():
            raise ValueError("Retry reasons are mandatory")
        with self.lock():
            changed = self.db.execute("UPDATE slots SET status='retry_allowed' WHERE id=? AND status='not_sent'", (slot,))
            if changed.rowcount != 1:
                raise CheckpointBlocked("Only a certified unsubmitted request can be retried")
            self.db.execute("INSERT INTO retries VALUES(?,?)", (slot, reason))

    def call(self, job: str, stage: str, ordinal: int, prompt: str, version: str,
             settings: ModelSettings, transport: Transport) -> tuple[Reply, dict]:
        if stage not in ("assessment", "generation") or transport.adapter_id != self.adapter_id:
            raise ValueError("Invalid provider stage or adapter identity")
        slot = fingerprint([job, stage, ordinal])
        request = fingerprint([slot, version, prompt, asdict(settings), self.adapter_id])
        with self.lock():
            old = self.db.execute("SELECT request_sha,status,result FROM slots WHERE id=?", (slot,)).fetchone()
            if old is not None:
                if old[0] != request:
                    raise CheckpointBlocked("Provider slot fingerprint changed")
                if old[1] == "complete":
                    cache = json.loads(old[2])
                    return Reply(**cache["reply"]), {**cache["trace"], "reused": True, "attempts_this_run": 0,
                                                      "provider_calls_this_run": 0}
                if old[1] != "retry_allowed":
                    raise CheckpointBlocked(f"Provider slot is {old[1]}; automatic resubmission is blocked")
            total = self.db.execute("SELECT count(*) FROM attempts").fetchone()[0]
            stage_count = self.db.execute("SELECT count(*) FROM attempts WHERE stage=?", (stage,)).fetchone()[0]
            if total >= self.budget.total or stage_count >= getattr(self.budget, stage):
                raise CheckpointBlocked("Provider attempt budget exhausted")
            self.db.execute("INSERT OR REPLACE INTO slots VALUES(?,?,?,'pending',NULL)", (slot, request, stage))
            attempt = self.db.execute(
                "INSERT INTO attempts(slot,stage,status) VALUES(?,?,'pending')", (slot, stage)).lastrowid
        started = perf_counter_ns()
        try:
            reply = transport.send(prompt, settings, request)
            if not isinstance(reply, Reply):
                raise TypeError("Transport did not return a receipt")
        except Exception as error:
            certainty = isinstance(error, DefinitelyNotSent)
            status = "not_sent" if certainty else "uncertain"
            with self.lock():
                self.db.execute("UPDATE attempts SET status=?,dispatch=?,error=? WHERE id=?",
                                (status, 0 if certainty else None, type(error).__name__, attempt))
                self.db.execute("UPDATE slots SET status=? WHERE id=?", (status, slot))
            raise CheckpointBlocked(f"Provider attempt {status}; fingerprint {request}") from error
        trace = {"slot": slot, "request_fingerprint": request, "stage": stage, "prompt_version": version,
                 "provider_request_id": reply.provider_request_id, "provider_wall_ns": perf_counter_ns() - started,
                 "reported_input_tokens": reply.reported_input_tokens, "reported_output_tokens": reply.reported_output_tokens,
                 "estimated_input_tokens": estimate_tokens(prompt), "estimated_output_tokens": estimate_tokens(reply.text),
                 "reused": False, "attempts_this_run": 1, "provider_calls_this_run": 1}
        payload = json.dumps({"reply": asdict(reply), "trace": trace}, sort_keys=True, ensure_ascii=False, allow_nan=False)
        with self.lock():
            self.db.execute("UPDATE slots SET status='complete',result=? WHERE id=?", (payload, slot))
            self.db.execute("UPDATE attempts SET status='complete',dispatch=1 WHERE id=?", (attempt,))
        return reply, trace

    def accounting(self) -> dict:
        records = self.db.execute("SELECT stage,status,dispatch FROM attempts").fetchall()
        return {"reserved_attempts": len(records), "confirmed_provider_calls": sum(row[2] == 1 for row in records),
                "unknown_dispatch_attempts": sum(row[2] is None for row in records),
                "certified_not_sent": sum(row[2] == 0 for row in records),
                "explicit_retries": self.db.execute("SELECT count(*) FROM retries").fetchone()[0]}


@contextmanager
def open_checkpoint(path: Path, fingerprint_: str, budget: Budget, adapter_id: str):
    db = sqlite3.connect(path, timeout=30)
    try:
        db.execute("PRAGMA synchronous=FULL")
        yield ProviderCheckpoint(db, fingerprint_, budget, adapter_id)
    finally:
        db.close()
