"""FastAPI surfaces with separate localhost administration and reviewer access."""

from collections import defaultdict, deque
from ipaddress import ip_address
import json
from pathlib import Path
from random import Random
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from .db import PortalError, active_round, configure_round, event, identifier, now, settings
from .interchange import backup_database, csv_bytes, export_payload
from .statistics import participation
from .workflow import adjudicate, expert_queue, next_expert, next_student, save, student_header

STATIC = Path(__file__).resolve().parent / "static"
BODY_LIMIT = 16384


class Limiter:
    def __init__(self):
        self.lock = Lock()
        self.events = defaultdict(deque)

    def allow(self, group, source, maximum):
        clock = monotonic()
        with self.lock:
            if len(self.events) >= 4096:
                expired = [k for k, bucket in self.events.items() if not bucket or clock - bucket[-1] > 60]
                for key in expired:
                    del self.events[key]
                if len(self.events) >= 4096 and (group, source) not in self.events:
                    return False
            bucket = self.events[group, source]
            while bucket and clock - bucket[0] >= 60:
                bucket.popleft()
            if len(bucket) >= maximum:
                return False
            bucket.append(clock)
            return True


def error(status, message):
    return JSONResponse({"error": message}, status_code=status)


def loopback(host):
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


async def request_json(request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise PortalError(415, "Use JSON for this action.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > BODY_LIMIT:
            raise PortalError(413, "Request is too large.")
    try:
        result = json.loads(body)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("Invalid JSON body.") from exc
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object.")
    return result


def application(store, surface, allowed_hosts=()):
    if surface not in ("review", "admin"):
        raise ValueError("Unknown portal surface.")
    administrative = surface == "admin"
    cookie = "portal_admin" if administrative else "portal_review"
    portal = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    limiter = Limiter()
    valid_review_hosts = {"127.0.0.1", "::1", "localhost", *allowed_hosts}

    @portal.middleware("http")
    async def security(request, call_next):
        address = request.client.host if request.client else ""
        try:
            host = urlsplit("//" + request.headers.get("host", "")).hostname
        except ValueError:
            host = None
        if administrative and (not loopback(address) or host not in {"localhost", "127.0.0.1", "::1"}):
            return error(403, "Administration is available on localhost only.")
        if not administrative and host not in valid_review_hosts:
            return error(403, "Use the exact local portal address shown at startup.")
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            expected = f"{request.url.scheme}://{request.headers.get('host','')}"
            if (origin and origin != expected) or request.headers.get("sec-fetch-site") == "cross-site":
                return error(403, "Cross-site actions are blocked.")
            larger = request.headers.get("content-length", "0")
            if not larger.isdecimal() or int(larger) > BODY_LIMIT:
                return error(413, "Request is too large.")
            action = "login" if request.url.path == "/api/login" else "write"
            maximum = (12 if administrative else 160) if action == "login" else 900
            if not limiter.allow(action, address, maximum):
                response = error(429, "Too many requests. Wait a minute and try again.")
                response.headers["Retry-After"] = "60"
                return response
        response = await call_next(request)
        response.headers.update({
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; "
                                       "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
                                       "base-uri 'none'; object-src 'none'; form-action 'self'",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        })
        return response

    @portal.exception_handler(PortalError)
    async def portal_error(_request, exc):
        return error(exc.status, exc.message)

    @portal.exception_handler(ValueError)
    @portal.exception_handler(KeyError)
    @portal.exception_handler(TypeError)
    async def input_error(_request, exc):
        return error(400, str(exc) if isinstance(exc, ValueError) else "Invalid or missing request fields.")

    def actor(request, roles, mutate=False):
        token = request.cookies.get(cookie)
        if not token:
            raise PortalError(401, "Sign in to continue.")
        current = store.authentication(token)
        if current["role"] not in roles:
            raise PortalError(403, "This action is not available to your role.")
        from hmac import compare_digest
        if mutate and not compare_digest(current["csrf"], request.headers.get("x-csrf-token", "")):
            raise PortalError(403, "The session security token is missing or expired.")
        return current

    @portal.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @portal.get("/ui.css")
    def stylesheet():
        return FileResponse(STATIC / "ui.css", media_type="text/css")

    @portal.get("/ui.js")
    def javascript():
        return FileResponse(STATIC / "ui.js", media_type="text/javascript")

    @portal.get("/health")
    def health():
        return {"status": "ok"}

    @portal.get("/api/info")
    def info():
        with store.db() as db:
            return {"surface": surface, "demonstration": settings(db, "mode") == "demo"}

    @portal.post("/api/login")
    async def login(request: Request):
        body = await request_json(request)
        credential = body.get("credential")
        admin_login = body.get("admin") is True
        from starlette.concurrency import run_in_threadpool
        token, session = await run_in_threadpool(store.login, credential, surface, admin_login)
        result = JSONResponse(session)
        result.set_cookie(cookie, token, httponly=True, secure=request.url.scheme == "https",
                          samesite="strict", max_age=43200, path="/")
        return result

    @portal.get("/api/me")
    def identity(request: Request):
        me = actor(request, ("admin", "expert") if administrative else ("student",))
        return {k: me[k] for k in ("reviewer", "role", "csrf")}

    @portal.post("/api/logout")
    async def logout(request: Request):
        await request_json(request)
        me = actor(request, ("admin", "expert") if administrative else ("student",), mutate=True)
        with store.db(True) as db:
            db.execute("DELETE FROM sessions WHERE token_hash=?", (me["token_hash"],))
        response = JSONResponse({"logged_out": True})
        response.delete_cookie(cookie, path="/")
        return response

    if not administrative:
        @portal.get("/api/student")
        def student(request: Request):
            me = actor(request, ("student",))
            with store.db() as db:
                return student_header(db, me["reviewer"])

        @portal.post("/api/consent")
        async def consent(request: Request):
            me = actor(request, ("student",), mutate=True)
            body = await request_json(request)
            store.consent(me["reviewer"], body.get("adult"), body.get("voluntary"), body.get("notice_hash"))
            return {"consented": True}

        @portal.post("/api/student/next")
        async def next_task(request: Request):
            me = actor(request, ("student",), mutate=True)
            await request_json(request)
            from starlette.concurrency import run_in_threadpool
            return await run_in_threadpool(next_student, store, me["reviewer"])

        @portal.post("/api/withdraw")
        async def withdraw(request: Request):
            me = actor(request, ("student",), mutate=True)
            body = await request_json(request)
            if body.get("withdraw") is not True:
                raise ValueError("Confirm withdrawal.")
            store.revoke(me["reviewer"], withdrawn=True)
            response = JSONResponse({"withdrawn": True})
            response.delete_cookie(cookie, path="/")
            return response

    @portal.post("/api/task/{assignment_id}/save")
    @portal.post("/api/task/{assignment_id}/submit")
    async def write_task(request: Request, assignment_id: str):
        me = actor(request, ("expert",) if administrative else ("student",), mutate=True)
        body = await request_json(request)
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(save, store, me["reviewer"], me["role"], assignment_id,
                                       body["version"], body["answers"], body.get("rationale", ""),
                                       request.url.path.endswith("/submit"))

    if not administrative:
        return portal

    @portal.get("/expert")
    def expert_page():
        return FileResponse(STATIC / "index.html")

    @portal.get("/api/expert/queue")
    def expert_list(request: Request):
        actor(request, ("expert",))
        with store.db() as db:
            return {"queue": expert_queue(db)}

    @portal.post("/api/expert/next")
    async def expert_next(request: Request):
        me = actor(request, ("expert",), mutate=True)
        body = await request_json(request)
        return {"task": next_expert(store, me["reviewer"], body["unit"])}

    @portal.get("/api/expert/discussion/{unit_id}")
    def expert_discussion(request: Request, unit_id: str):
        me = actor(request, ("expert",))
        with store.db() as db:
            study = active_round(db)
            if unit_id not in {row["id"] for row in expert_queue(db)}:
                raise PortalError(404, "No expert review is assigned for this unit.")
            own = db.execute("SELECT 1 FROM judgments WHERE round=? AND unit=? AND reviewer=? AND role='expert'",
                             (study["id"], unit_id, me["reviewer"])).fetchone()
            if not own:
                raise PortalError(409, "Submit your independent expert judgment before viewing disagreement.")
            record = db.execute("SELECT content,kind FROM units WHERE id=? AND restricted=0", (unit_id,)).fetchone()
            prior = db.execute("""SELECT j.role,j.answers,j.rationale FROM judgments j
                JOIN reviewers r ON r.id=j.reviewer WHERE j.round=? AND j.unit=? AND r.state<>'withdrawn'
                  AND j.purpose IN ('research','expert') ORDER BY j.submitted,j.id""",
                               (study["id"], unit_id)).fetchall()
            from .schema import dimensions
            content = json.loads(record["content"])
            return {"content":content, "prior":[dict(row) for row in prior],
                    "dimensions":[*dimensions(content, record["kind"]), "technical","corpus_answerability","disposition"]}

    @portal.post("/api/expert/adjudicate")
    async def expert_decision(request: Request):
        me = actor(request, ("expert", "admin"), mutate=True)
        body = await request_json(request)
        with store.db() as db:
            study = active_round(db)
            eligible = {r["id"] for r in expert_queue(db)}
            if not study["ethics"] or body["unit"] not in eligible:
                raise PortalError(403, "An explicitly approved expert unit is required.")
            if me["role"] == "expert" and not db.execute(
                "SELECT 1 FROM judgments WHERE round=? AND unit=? AND reviewer=? AND role='expert'",
                (study["id"], body["unit"], me["reviewer"])).fetchone():
                raise PortalError(409, "Submit your independent expert judgment before adjudication.")
        return adjudicate(store, me["reviewer"], body["unit"], body["decisions"], body["rationale"])

    @portal.get("/api/admin/rounds")
    def round_list(request: Request):
        actor(request, ("admin",))
        with store.db() as db:
            return {"round": dict(active_round(db)), "all": [dict(r) for r in db.execute("SELECT * FROM rounds ORDER BY created DESC")]}

    @portal.post("/api/admin/rounds")
    async def rounds(request: Request):
        actor(request, ("admin",), mutate=True)
        body = await request_json(request)
        operation = body.pop("action", "")
        if operation == "create":
            with store.db(True) as db:
                return {"id": configure_round(db, **body)}
        if operation == "select":
            with store.db(True) as db:
                if active_round(db)["state"] == "open":
                    raise PortalError(409, "Pause or close the active session first.")
                if not db.execute("SELECT 1 FROM rounds WHERE id=?", (body["id"],)).fetchone():
                    raise PortalError(404, "Session not found.")
                db.execute("UPDATE settings SET value=? WHERE key='round'", (body["id"],))
                return {"selected": True}
        store.change_round_state(operation)
        return {"state": operation}

    @portal.get("/api/admin/stats")
    def stats(request: Request):
        actor(request, ("admin",))
        with store.db() as db:
            return participation(db)

    @portal.get("/api/admin/units")
    def units(request: Request, q: str = "", kind: str = "", eligibility: str = "", offset: int = 0):
        actor(request, ("admin",))
        if offset < 0 or offset > 100000 or len(q) > 150 or len(kind) > 30 or len(eligibility) > 30:
            raise ValueError("Invalid task filters.")
        with store.db() as db:
            args = (q, "%" + q + "%", "%" + q + "%", kind, kind, eligibility, eligibility, offset)
            sql = """SELECT u.id,u.kind,u.partition,u.domain,u.category,u.difficulty,u.restricted,u.expert_locked,
                    COALESCE(a.eligibility,'pending') eligibility,COALESCE(a.share,0) share,a.purpose,
                    CASE WHEN a.key_json IS NULL THEN 0 ELSE 1 END key_set
                FROM units u LEFT JOIN approvals a ON a.unit=u.id
                WHERE (?='' OR u.id LIKE ? OR json_extract(u.content,'$.question') LIKE ?)
                  AND (?='' OR u.kind=?) AND (?='' OR COALESCE(a.eligibility,'pending')=?)
                ORDER BY u.kind,u.id LIMIT 51 OFFSET ?"""
            records = [dict(row) for row in db.execute(sql, args)]
            return {"rows": records[:50], "more": len(records) > 50}

    @portal.get("/api/admin/unit/{unit_id}")
    def unit_detail(request: Request, unit_id: str):
        actor(request, ("admin",))
        with store.db() as db:
            row = db.execute("SELECT * FROM units WHERE id=? AND restricted=0", (unit_id,)).fetchone()
            if not row:
                raise PortalError(404, "The unit is restricted or unavailable.")
            approval = db.execute("SELECT * FROM approvals WHERE unit=?", (unit_id,)).fetchone()
            study = active_round(db)
            prior = db.execute("""SELECT reviewer,role,purpose,answers,rationale,submitted FROM judgments
                WHERE unit=? AND round=? ORDER BY submitted,id""", (unit_id, study["id"])).fetchall()
            decisions = db.execute("SELECT * FROM adjudications WHERE unit=? AND round=? ORDER BY created,rowid",
                                   (unit_id, study["id"])).fetchall()
            from .schema import dimensions
            content = json.loads(row["content"])
            return {"id": row["id"], "content": content, "dimensions": dimensions(content, row["kind"]),
                    "provenance": json.loads(row["provenance"]), "approval": dict(approval) if approval else None,
                    "judgments": [dict(item) for item in prior], "adjudications": [dict(item) for item in decisions]}

    @portal.post("/api/admin/approval")
    async def approval(request: Request):
        actor(request, ("admin",), mutate=True)
        body = await request_json(request)
        store.approve(body["unit"], body["eligibility"], body["share"], body["purpose"],
                      body.get("answer_key"), body.get("notes", ""), body.get("key_reviewed"))
        return {"approved": True}

    @portal.post("/api/admin/reviewers")
    async def reviewers(request: Request):
        actor(request, ("admin",), mutate=True)
        body = await request_json(request)
        if body.get("revoke"):
            store.revoke(body["revoke"])
            return {"revoked": True}
        return store.issue_code(body["role"])

    @portal.post("/api/admin/audit")
    async def audit(request: Request):
        actor(request, ("admin",), mutate=True)
        body = await request_json(request)
        count, seed = body.get("count", 5), body.get("seed", 31)
        if type(count) is not int or not 1 <= count <= 100 or type(seed) is not int or not -(2**31) <= seed < 2**31:
            raise ValueError("Invalid audit parameters.")
        with store.db(True) as db:
            study = active_round(db)
            if not study["ethics"] or study["state"] == "draft":
                raise PortalError(409, "Ethics confirmation and an opened session are required.")
            data = participation(db)
            explicit = body.get("disagreement")
            if explicit:
                if explicit not in data["disagreement_queue"]:
                    raise ValueError("The unit is not in the disagreement queue.")
                selection = [explicit]
            else:
                already = {r[0] for r in db.execute("SELECT unit FROM audit_queue WHERE round=?", (study["id"],))}
                pool = sorted(set(data["unanimous_pool"]) - already)
                selection = Random(seed).sample(pool, min(count, len(pool)))
            for unit in selection:
                db.execute("INSERT OR IGNORE INTO audit_queue VALUES(?,?,?,?)", (study["id"], unit, now(), seed))
            event(db, "expert_queue_selection", study["id"], {"seed": seed, "units": selection})
            return {"selected": selection}

    @portal.get("/api/admin/export/{format_name}")
    def export(request: Request, format_name: str):
        actor(request, ("admin",))
        with store.db() as db:
            payload = export_payload(db)
        if format_name == "json":
            body, mime = json.dumps(payload, ensure_ascii=False, indent=2).encode(), "application/json"
        elif format_name == "csv":
            body, mime = csv_bytes(payload), "text/csv"
        else:
            raise PortalError(404, "Unknown export format.")
        return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="human-evaluation.{format_name}"'})

    @portal.post("/api/admin/backup")
    async def backup(request: Request):
        actor(request, ("admin",), mutate=True)
        await request_json(request)
        name = "portal-backup-" + str(now()) + "-" + identifier() + ".sqlite3"
        from starlette.concurrency import run_in_threadpool
        await run_in_threadpool(backup_database, store.path, store.path.parent / "backups" / name)
        return {"name": name, "folder": "backups"}

    return portal
