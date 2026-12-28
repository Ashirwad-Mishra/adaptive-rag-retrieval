"""Student qualification, balanced review assignments and expert decisions."""

from collections import Counter
import json

from .db import PortalError, active_round, event, identifier, now, require_reviewer, settings
from .schema import DIMENSIONS, checked_judgments, digest, dimensions, display_dimensions, json_text, plain


def consented(db, reviewer, study):
    return bool(db.execute("SELECT 1 FROM eligibility_attestations WHERE reviewer=? AND round=? AND notice_hash=?",
                           (reviewer, study["id"], digest(study["consent"]))).fetchone())


def attempt_scores(db, reviewer, study):
    return [row[0] for row in db.execute("""SELECT score FROM judgments
        WHERE round=? AND reviewer=? AND purpose='calibration' ORDER BY submitted,id""",
        (study["id"], reviewer))]


def progress(db, reviewer, study):
    scores = attempt_scores(db, reviewer, study)
    done = db.execute("SELECT COUNT(*) FROM judgments WHERE round=? AND reviewer=? AND purpose='research'",
                      (study["id"], reviewer)).fetchone()[0]
    enough = len(scores) >= study["calibration_n"]
    return {"calibration_done": len(scores), "calibration_target": study["calibration_n"],
            "qualification": ("qualified" if sum(scores) / len(scores) >= study["threshold"] else "needs_review")
            if enough else "calibration", "qualified": enough and sum(scores) / len(scores) >= study["threshold"],
            "completed": done}


def student_header(db, reviewer):
    study = active_round(db)
    return {"name": study["name"], "state": study["state"], "demo": settings(db, "mode") == "demo",
            "consent_required": not consented(db, reviewer, study), "notice": study["consent"],
            "notice_hash": digest(study["consent"]), "progress": progress(db, reviewer, study)}


def expire(db, study_id):
    clock = now()
    changed = db.execute("""UPDATE assignments SET state='expired' WHERE round=? AND state='active'
                            AND expires<=?""", (study_id, clock)).rowcount
    if changed:
        event(db, "lease_expiry", study_id, {"count": changed})


def fetch_unit(db, unit):
    return db.execute("""SELECT u.*,a.eligibility,a.share,a.purpose,a.key_json FROM units u
        JOIN approvals a ON a.unit=u.id WHERE u.id=? AND u.restricted=0""", (unit,)).fetchone()


def expert_dimensions(content, kind):
    return list(dict.fromkeys([*dimensions(content, kind), "technical", "sufficiency",
                               "corpus_answerability", "disposition"]))


def make_assignment(db, study, reviewer, row, purpose):
    aid = identifier()
    content = json.loads(row["content"])
    fields = expert_dimensions(content, row["kind"]) if purpose == "expert" else dimensions(content, row["kind"])
    clock = now()
    db.execute("""INSERT INTO assignments(id,round,unit,reviewer,purpose,state,dims,version,created,touched,expires,key_snapshot)
        VALUES(?,?,?,?,?,'active',?,?,?,?,?,?)""",
               (aid, study["id"], row["id"], reviewer, purpose, json_text(fields), row["eversion"],
                clock, clock, clock + study["lease_seconds"], row["key_json"] if purpose in {"calibration", "qc"} else None))
    return db.execute("SELECT * FROM assignments WHERE id=?", (aid,)).fetchone()


def task(db, assignment):
    unit = fetch_unit(db, assignment["unit"])
    if not unit:
        raise PortalError(404, "The review unit is unavailable.")
    purpose = assignment["purpose"]
    if purpose != "expert" and (unit["share"] != 1 or unit["eligibility"] != "non_expert"):
        raise PortalError(403, "The review unit is no longer available.")
    content = json.loads(unit["content"])
    draft = json.loads(assignment["draft"]) if assignment["draft"] else None
    return {"assignment_id": assignment["id"], "version": assignment["version"],
            "stage": "practice_calibration" if purpose == "calibration" else "expert" if purpose == "expert" else "evaluation",
            "question": content["question"], "evidence": content["evidence"], "answer": content["answer"],
            "terminology": content.get("terminology", []), "dimensions": display_dimensions(json.loads(assignment["dims"])),
            "draft": draft, "expires": assignment["expires"]}


def candidate_rows(db, study, reviewer, purpose):
    return db.execute("""SELECT u.*,a.key_json,
            (SELECT COUNT(*) FROM judgments j JOIN reviewers r ON r.id=j.reviewer
             WHERE j.unit=u.id AND j.round=? AND j.purpose=? AND r.state<>'withdrawn') AS completed,
            (SELECT COUNT(*) FROM assignments x JOIN reviewers r ON r.id=x.reviewer
             WHERE x.unit=u.id AND x.round=? AND x.purpose=? AND r.state<>'withdrawn'
                 AND x.state IN ('active','submitted')) AS occupied
        FROM units u JOIN approvals a ON a.unit=u.id
        WHERE u.restricted=0 AND a.share=1 AND a.eligibility='non_expert' AND a.purpose=?
          AND NOT EXISTS (SELECT 1 FROM assignments x WHERE x.unit=u.id AND x.round=? AND x.reviewer=?)
          AND NOT EXISTS (SELECT 1 FROM judgments j JOIN assignments origin ON origin.id=j.id
              WHERE j.unit=u.id AND j.reviewer=? AND j.purpose IN ('research','expert') AND origin.version=u.eversion)
          AND (?<>'research' OR NOT EXISTS (SELECT 1 FROM assignments y JOIN units prior ON prior.id=y.unit
              WHERE y.round=? AND y.reviewer=? AND y.purpose='calibration' AND prior.qversion=u.qversion))
        ORDER BY u.id""", (study, purpose, study, purpose, purpose, study, reviewer, reviewer, purpose, study, reviewer)).fetchall()


def balanced_pick(db, study, reviewer, choices):
    prior = db.execute("""SELECT u.category,u.domain,u.difficulty,u.kind FROM judgments j
        JOIN units u ON j.unit=u.id WHERE j.round=? AND j.reviewer=? AND j.purpose='research'""",
                       (study, reviewer)).fetchall()
    axes = ("category", "domain", "difficulty", "kind")
    usage = Counter((axis, row[axis]) for row in prior for axis in axes)
    return min(choices, key=lambda row: (row["completed"], row["occupied"], sum(usage[axis, row[axis]] for axis in axes), row["id"]))


def next_student(store, reviewer):
    with store.db(True) as db:
        require_reviewer(db, reviewer, "student")
        study = active_round(db)
        header = student_header(db, reviewer)
        if study["state"] != "open" or not study["ethics"] or header["consent_required"]:
            return {**header, "task": None}
        expire(db, study["id"])
        old = db.execute("SELECT * FROM assignments WHERE round=? AND reviewer=? AND state='active'",
                         (study["id"], reviewer)).fetchone()
        if old:
            return {**header, "task": task(db, old)}
        actor = header["progress"]
        if actor["qualification"] == "needs_review":
            return {**header, "task": None}
        purpose = "research" if actor["qualified"] else "calibration"
        if purpose == "research" and study["qc_every"]:
            count = db.execute("SELECT COUNT(*) FROM judgments WHERE round=? AND reviewer=? AND purpose='qc'",
                               (study["id"], reviewer)).fetchone()[0]
            if actor["completed"] // study["qc_every"] > count:
                qc = candidate_rows(db, study["id"], reviewer, "qc")
                if qc:
                    return {**header, "task": task(db, make_assignment(db, study, reviewer, qc[0], "qc"))}
        choices = candidate_rows(db, study["id"], reviewer, purpose)
        if purpose == "research":
            choices = [item for item in choices if item["occupied"] < study["replicas"]]
        if not choices:
            return {**header, "task": None, "pool_empty": True}
        chosen = balanced_pick(db, study["id"], reviewer, choices)
        return {**header, "task": task(db, make_assignment(db, study, reviewer, chosen, purpose))}


def skip_assignment(store, reviewer, role, aid):
    with store.db(True) as db:
        require_reviewer(db, reviewer, role)
        study = active_round(db)
        if study["state"] != "open" or not study["ethics"] or (role == "student" and not consented(db, reviewer, study)):
            raise PortalError(403, "Collection is paused or consent is incomplete.")
        changed = db.execute("""UPDATE assignments SET state='skipped',draft=NULL,touched=?
            WHERE id=? AND reviewer=? AND round=? AND state='active' AND expires>? AND (purpose='expert')=?""",
                             (now(), aid, reviewer, study["id"], now(), role == "expert")).rowcount
        if changed != 1:
            raise PortalError(409, "This assignment is no longer available.")
        event(db, "reviewer_skipped", reviewer, {"assignment": aid})


def expert_queue(db):
    study = active_round(db)
    if not study["ethics"] or study["state"] == "draft":
        return []
    return [dict(r) for r in db.execute("""SELECT u.id,u.kind,u.category,u.domain,
        CASE WHEN q.unit IS NULL THEN 'expert_review' ELSE 'consensus_audit' END reason
        FROM units u JOIN approvals a ON a.unit=u.id
        LEFT JOIN audit_queue q ON q.unit=u.id AND q.round=?
        WHERE u.restricted=0 AND (a.eligibility='expert' OR q.unit IS NOT NULL) ORDER BY u.id""", (study["id"],))]


def already_reviewed(db, unit, reviewer, version):
    return db.execute("""SELECT 1 FROM judgments j JOIN assignments a ON j.id=a.id
        WHERE j.unit=? AND j.reviewer=? AND a.version=? AND j.purpose IN ('research','expert') LIMIT 1""",
                      (unit, reviewer, version)).fetchone() is not None


def next_expert(store, reviewer, unit=None):
    with store.db(True) as db:
        require_reviewer(db, reviewer, "expert")
        study = active_round(db)
        if study["state"] != "open" or not study["ethics"]:
            return None
        expire(db, study["id"])
        eligible = {row["id"] for row in expert_queue(db)}
        if unit is not None and unit not in eligible:
            raise PortalError(404, "No expert review is assigned for this unit.")
        choices = db.execute("""SELECT u.id,a.id AS assignment_id,
            (SELECT COUNT(*) FROM judgments j WHERE j.round=? AND j.unit=u.id AND j.purpose='expert') AS completed
            FROM units u
            LEFT JOIN assignments a ON a.round=? AND a.reviewer=? AND a.unit=u.id
            WHERE u.restricted=0
              AND (a.id IS NULL OR (a.purpose='expert' AND a.state IN ('active','expired') AND a.version=u.eversion))
              AND NOT EXISTS (SELECT 1 FROM judgments j JOIN assignments origin ON origin.id=j.id
                  WHERE j.unit=u.id AND j.reviewer=? AND j.purpose IN ('research','expert') AND origin.version=u.eversion)
            ORDER BY CASE a.state WHEN 'active' THEN 0 WHEN 'expired' THEN 1 ELSE 2 END,
                a.touched DESC, completed, u.id""", (study["id"], study["id"], reviewer, reviewer)).fetchall()
        choice = next((row for row in choices if row["id"] in eligible and (unit is None or row["id"] == unit)), None)
        if choice is None:
            if unit is not None:
                raise PortalError(409, "This expert assignment has already been used.")
            return None
        aid = choice["assignment_id"]
        if aid:
            clock = now()
            db.execute("UPDATE assignments SET state='active',touched=?,expires=? WHERE id=?",
                       (clock, clock + study["lease_seconds"], aid))
            assignment = db.execute("SELECT * FROM assignments WHERE id=?", (aid,)).fetchone()
        else:
            assignment = make_assignment(db, study, reviewer, fetch_unit(db, choice["id"]), "expert")
        return task(db, assignment)


def save(store, reviewer, role, aid, version, answers, rationale, final=False):
    plain(rationale, 1200, "explanation", optional=True)
    with store.db(True) as db:
        require_reviewer(db, reviewer, role)
        study = active_round(db)
        assignment = db.execute("SELECT * FROM assignments WHERE id=? AND reviewer=?", (aid, reviewer)).fetchone()
        if not assignment or (assignment["purpose"] == "expert") != (role == "expert"):
            raise PortalError(404, "Review assignment not found.")
        if assignment["state"] == "submitted":
            if final:
                event(db, "duplicate_submission", reviewer, {"assignment": aid})
            return {"submitted": True, "already_submitted": True}
        if assignment["state"] != "active" or assignment["expires"] <= now() or assignment["round"] != study["id"]:
            raise PortalError(409, "The assignment expired or belongs to a different session.")
        if role == "student" and (study["state"] != "open" or not study["ethics"] or not consented(db, reviewer, study)):
            raise PortalError(403, "Collection is paused or consent is incomplete.")
        unit = fetch_unit(db, assignment["unit"])
        if not unit or version != assignment["version"] or unit["eversion"] != version:
            raise PortalError(409, "Review content changed.")
        if role == "student" and (not unit["share"] or unit["eligibility"] != "non_expert"):
            raise PortalError(403, "This unit was withdrawn from student review.")
        if role == "expert" and (study["state"] != "open" or
                                 assignment["unit"] not in {row["id"] for row in expert_queue(db)}):
            raise PortalError(403, "Expert review is no longer available for this unit.")
        fields = json.loads(assignment["dims"])
        if final and isinstance(answers, dict) and set(answers) < set(fields):
            event(db, "missing_responses", reviewer, {"assignment": aid, "missing": len(set(fields)-set(answers))})
            return {"submitted": False, "missing_responses": True}
        checked_judgments(answers, fields, partial=not final)
        clock = now()
        if not final:
            db.execute("UPDATE assignments SET draft=?,touched=?,expires=? WHERE id=?",
                       (json_text({"answers": answers, "rationale": rationale}), clock, clock + study["lease_seconds"], aid))
            return {"saved": True}
        if role == "expert" and not rationale.strip():
            raise ValueError("Expert judgments require rationale.")
        if assignment["purpose"] in {"research", "expert"} and already_reviewed(db, unit["id"], reviewer, version):
            db.execute("UPDATE assignments SET state='duplicate',draft=NULL WHERE id=?", (aid,))
            event(db, "duplicate_submission", reviewer, {"assignment": aid})
            return {"submitted": True, "already_submitted": True}
        key = json.loads(assignment["key_snapshot"]) if assignment["key_snapshot"] else None
        score = sum(answers[k] == v for k, v in key.items()) / len(key) if key else None
        db.execute("INSERT INTO judgments VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (aid, study["id"], assignment["unit"], reviewer, role, assignment["purpose"], json_text(answers),
                    rationale, clock, max(0, clock - assignment["created"]), score))
        db.execute("UPDATE assignments SET state='submitted',draft=NULL WHERE id=?", (aid,))
        event(db, "submitted", reviewer, {"assignment": aid})
        return {"submitted": True}


def adjudicate(store, actor, unit, decisions, rationale):
    plain(rationale, 1500, "adjudication rationale")
    if not isinstance(decisions, dict) or not decisions:
        raise ValueError("An explicit expert decision is required.")
    checked_judgments(decisions, DIMENSIONS, partial=True)
    with store.db(True) as db:
        study = active_round(db)
        reviewed = db.execute("SELECT 1 FROM judgments WHERE round=? AND unit=? AND role='expert' LIMIT 1",
                              (study["id"], unit)).fetchone()
        if not reviewed:
            raise PortalError(409, "Record an independent expert judgment before adjudication.")
        key = identifier()
        db.execute("INSERT INTO adjudications VALUES(?,?,?,?,?,?,?)",
                   (key, study["id"], unit, actor, json_text(decisions), rationale, now()))
        event(db, "adjudication_appended", unit, {"id": key})
        return {"adjudication_id": key}
