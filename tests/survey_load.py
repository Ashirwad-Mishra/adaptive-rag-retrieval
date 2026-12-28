"""Exercise 100 reviewer accounts, each retrying once over real localhost HTTP."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter, sleep

import httpx
import uvicorn

from app.human_portal.__main__ import survey_demo
from app.human_portal.db import Store
from app.human_portal.web import application
from tests.test_survey import PASSWORD, SURVEY, submission


USERS = 100


async def load(url):
    async def review(number):
        async with httpx.AsyncClient(base_url=url, timeout=90, trust_env=False) as client:
            async def call(method, path, body=None):
                result = await client.request(method, SURVEY + path, json=body)
                result.raise_for_status()
                return result.json()

            await call("GET", "/notice")
            identity = await call("POST", "/enter", {"name": f"Test reviewer {number}", "pin": "074192",
                                                    "experience": "Synthetic experience"})
            client.headers["X-CSRF-Token"] = identity["csrf"]
            item = (await call("POST", "/next", {}))["item"]
            body = submission(item)
            attempts = await asyncio.gather(*(call("POST", "/submit", body) for _ in range(2)))
            assert all(response["submitted"] for response in attempts)
            assert sum(response["already_submitted"] for response in attempts) == 1
            return item["submission_id"]

    return await asyncio.gather(*(review(number) for number in range(USERS)))


def main():
    with TemporaryDirectory(prefix="survey-load-") as directory:
        store = Store(Path(directory) / "load.sqlite3")
        store.initialize(PASSWORD, demo=True)
        survey_demo(store)
        server = uvicorn.Server(uvicorn.Config(application(store, "review", survey=True),
                                              host="127.0.0.1", port=0, access_log=False, log_level="error"))
        worker = Thread(target=server.run, daemon=True)
        worker.start()
        deadline = perf_counter() + 10
        while worker.is_alive() and not server.started and perf_counter() < deadline:
            sleep(0.05)
        try:
            assert server.started
            port = server.servers[0].sockets[0].getsockname()[1]
            start = perf_counter()
            submitted = asyncio.run(load(f"http://127.0.0.1:{port}"))
            elapsed = perf_counter() - start
        finally:
            server.should_exit = True
            worker.join(10)
        with store.db() as db:
            saved = {row[0] for row in db.execute("SELECT id FROM survey_responses")}
            reviewers = db.execute("SELECT COUNT(DISTINCT reviewer) FROM survey_responses").fetchone()[0]
            integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
            legacy = db.execute("SELECT COUNT(*) FROM judgments").fetchone()[0]
        assert len(submitted) == len(set(submitted)) == USERS
        assert saved == set(submitted) and reviewers == USERS and legacy == 0 and integrity == "ok"
        print(json.dumps({"simulated_respondents": USERS, "http_requests": USERS * 5, "saved_responses": len(saved),
                          "duplicate_retries_suppressed": USERS, "sqlite_integrity": integrity,
                          "elapsed_seconds": round(elapsed, 3)}, indent=2))


if __name__ == "__main__":
    main()
