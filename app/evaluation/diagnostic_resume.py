"""Read-only dispatch gate for a single-worker diagnostic checkpoint ledger."""

from collections import Counter

from app.benchmark_data.identifiers import fingerprint
from app.evaluation.provider_checkpoint import CheckpointBlocked

FIRST_STAGE_CAPS = {"assessment": 70, "generation": 80}
CONTINGENCY_CAP = 15
TOTAL_CAP = 165


def dispatch_policy(db, job, stage, ordinal):
    """Check before the caller reserves a slot or waits for provider quota."""
    if stage not in FIRST_STAGE_CAPS:
        raise ValueError("Unknown provider stage")
    slot = fingerprint([job, stage, ordinal])
    prior = db.execute("SELECT status FROM slots WHERE id=?", (slot,)).fetchone()
    if prior and prior[0] == "complete":
        return "checkpoint_replay"
    attempts = db.execute("SELECT slot,stage FROM attempts ORDER BY id").fetchall()
    seen = set()
    stages = Counter()
    for previous_slot, previous_stage in attempts:
        if previous_slot not in seen:
            stages[previous_stage] += 1
            seen.add(previous_slot)
    if len(attempts) >= TOTAL_CAP:
        raise CheckpointBlocked("Combined diagnostic attempt budget exhausted")
    if not prior:
        if stages[stage] >= FIRST_STAGE_CAPS[stage]:
            raise CheckpointBlocked("Diagnostic first-attempt stage budget exhausted")
        return "first_attempt"
    if prior[0] == "retry_allowed" and slot in seen and len(attempts) - len(seen) < CONTINGENCY_CAP:
        return "certified_pre_dispatch_retry"
    raise CheckpointBlocked("Existing diagnostic slot is not eligible for another dispatch")
