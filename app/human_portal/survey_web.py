"""HTTP endpoints for reviewer entry and the localhost results dashboard."""

import json

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from .db import PortalError, identifier
from .identities import account_name
from .interchange import backup_database
from .schema import plain
from .survey import NOTICE, SESSION_LIFETIME, current_offer, enter, offer, payload, results, submit, survey_csv


def mount_review(portal, store, read_json, actor, signed_in, check_transport, limiter, cookie,
                 client_ip, is_https):
    @portal.get("/api/survey/notice")
    def notice():
        return {"notice": NOTICE}

    @portal.post("/api/survey/enter")
    async def enter_survey(request: Request, view: bool = False):
        check_transport(request)
        body = await read_json(request)
        _, key = account_name(body.get("name"))
        source = client_ip(request)
        if not limiter.allow("survey_account_ip", (key, source), 8):
            raise PortalError(429, "Too many attempts for this name. Try again in one minute.")
        identity = await run_in_threadpool(enter, store, body["name"], body.get("pin"), body.get("experience"), view)
        redirect = RedirectResponse("/api/survey/current", status_code=303) if view else None
        return signed_in(request, identity, response=redirect, lifetime=SESSION_LIFETIME)

    @portal.get("/api/survey/me")
    def reviewer_identity(request: Request):
        me = actor(request, ("student", "expert"))
        return {"reviewer": me["reviewer"], "csrf": me["csrf"]}

    @portal.get("/api/survey/current")
    def current(request: Request):
        me = actor(request, ("student", "expert"))
        with store.db() as db:
            state = current_offer(db, me["reviewer"], me["token_hash"])
        return {"reviewer": me["reviewer"], "csrf": me["csrf"], **state}

    @portal.post("/api/survey/next")
    async def next_item(request: Request, view: bool = False):
        me = actor(request, ("student", "expert"), mutate=True)
        body = await read_json(request)
        previous = plain(body.get("previous", ""), 80, "previous submission ID", optional=True)
        resume = plain(body.get("resume", ""), 80, "current submission ID", optional=True)
        return await run_in_threadpool(offer, store, me["reviewer"], me["role"], previous, resume,
                                       me["token_hash"] if view else "")

    @portal.post("/api/survey/submit")
    async def save_item(request: Request, view: bool = False):
        me = actor(request, ("student", "expert"), mutate=True)
        body = await read_json(request)
        result = await run_in_threadpool(submit, store, me["reviewer"], me["role"], body.get("submission_id"),
                                         body.get("answers"), body.get("comment", ""),
                                         me["token_hash"] if view else "")
        if view:
            return RedirectResponse("/api/survey/current", status_code=303)
        return result

    @portal.post("/api/survey/finish")
    async def finish(request: Request):
        me = actor(request, ("student", "expert"), mutate=True)
        await read_json(request)
        with store.db(True) as db:
            db.execute("DELETE FROM sessions WHERE token_hash=?", (me["token_hash"],))
        response = JSONResponse({"finished": True})
        response.delete_cookie(cookie, path="/", secure=is_https(request), httponly=True, samesite="strict")
        return response


def mount_admin(portal, store, actor, read_json):
    @portal.get("/api/survey-admin/results")
    def dashboard(request: Request):
        actor(request, ("admin",))
        with store.db() as db:
            return results(db)

    @portal.get("/api/survey-admin/export/{format}")
    def export(format: str, request: Request):
        actor(request, ("admin",))
        if format not in {"csv", "json"}:
            raise PortalError(404, "Export format not found.")
        with store.db() as db:
            data = payload(db)
        body, media = (survey_csv(data), "text/csv") if format == "csv" else (
            json.dumps(data, ensure_ascii=False, indent=2), "application/json")
        return Response(body, media_type=media,
                        headers={"Content-Disposition": f'attachment; filename="rag-survey.{format}"'})

    @portal.post("/api/survey-admin/backup")
    async def backup(request: Request):
        actor(request, ("admin",), mutate=True)
        body = await read_json(request)
        target = store.path.parent / "backups" / f"rag-survey-{identifier()}.sqlite3"
        await run_in_threadpool(backup_database, store.path, target)
        if body.get("download") is True:
            return FileResponse(target, media_type="application/octet-stream", filename="rag-survey.sqlite3")
        return {"file": str(target)}
