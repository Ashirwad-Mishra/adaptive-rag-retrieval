"""100 simultaneous synthetic reviews through the real localhost HTTP listener."""

import asyncio
from collections import Counter
import json
from pathlib import Path
from statistics import median, quantiles
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter, sleep

import httpx
import uvicorn

from app.human_portal.db import Store, configure_round
from app.human_portal.imports import put_units, unit
from app.human_portal.web import application

USERS = 100


def fixture(store):
    store.initialize("local synthetic load fixture", demo=True)
    with store.db(True) as db:
        configure_round(db, "Synthetic local load", ethics="Fictional performance fixture only.",
                        calibration_n=1, workload=1, qc_every=0)
    records = []
    for number in range(41):
        key = f"load-{number}"
        records.append(unit(key, "benchmark" if number else "calibration", key, key, "demo",
                            "What does the fictional note say?", [{"id":"E1","text":"It says the lamp is green."}],
                            None, {"artifact_sha256":"a"*64}, "factual", f"topic-{number%5}", "easy"))
    put_units(store, records)
    store.approve("load-0","non_expert",True,"calibration",{"clarity":"clear","direct_support":"yes"},
                  "Synthetic calibration only.",True)
    for number in range(1,41):
        store.approve(f"load-{number}","non_expert",True,"research",None,"Synthetic sharing fixture only.",False)
    store.change_round_state("open")
    return [f"Fictional reviewer {index}" for index in range(USERS)]


async def transactions(url, codes):
    begin = asyncio.Event()

    async def act(name):
        timing = []
        async with httpx.AsyncClient(base_url=url, timeout=90, trust_env=False) as http:
            async def call(method, path, body=None):
                started = perf_counter()
                response = await http.request(method,path,json=body)
                timing.append((perf_counter()-started)*1000)
                response.raise_for_status()
                return response.json()

            await begin.wait()
            started = perf_counter()
            session = await call("POST","/api/register",{"name":name,"pin":"4826","notice_acknowledged":True})
            http.headers["X-CSRF-Token"] = session["csrf"]
            status = await call("GET","/api/student")
            await call("POST","/api/consent",{"adult":True,"voluntary":True,"notice_hash":status["notice_hash"]})
            for kind in ("practice_calibration","evaluation"):
                task = (await call("POST","/api/student/next",{}))["task"]
                assert task["stage"] == kind
                body = {"version":task["version"],"answers":{"clarity":"clear","direct_support":"yes"},"rationale":""}
                await call("POST",f"/api/task/{task['assignment_id']}/save",body)
                assert (await call("POST",f"/api/task/{task['assignment_id']}/submit",body))["submitted"]
            return (perf_counter()-started)*1000,timing

    pending = [asyncio.create_task(act(code)) for code in codes]
    await asyncio.sleep(0)
    started = perf_counter()
    begin.set()
    complete = await asyncio.gather(*pending,return_exceptions=True)
    return complete, perf_counter()-started


def main():
    with TemporaryDirectory(prefix="portal-load-synthetic-") as folder:
        store = Store(Path(folder)/"load.sqlite3")
        codes = fixture(store)
        server = uvicorn.Server(uvicorn.Config(application(store,"review"),host="127.0.0.1",port=0,
                                              log_level="error",access_log=False,proxy_headers=False))
        worker = Thread(target=server.run,daemon=True)
        worker.start()
        while worker.is_alive() and not server.started:
            sleep(0.05)
        assert server.started
        port = server.servers[0].sockets[0].getsockname()[1]
        try:
            result,elapsed = asyncio.run(transactions(f"http://127.0.0.1:{port}",codes))
        finally:
            server.should_exit = True
            worker.join(timeout=10)
        passed = [item for item in result if not isinstance(item,BaseException)]
        errors = Counter(type(item).__name__ for item in result if isinstance(item,BaseException))
        durations = [val[0] for val in passed]
        requests = [time for _,all_times in passed for time in all_times]
        with store.db() as db:
            real = db.execute("SELECT count(*) FROM judgments WHERE purpose='research'").fetchone()[0]
            calibration = db.execute("SELECT count(*) FROM judgments WHERE purpose='calibration'").fetchone()[0]
            violations = db.execute("""SELECT count(*) FROM (SELECT unit FROM judgments WHERE purpose='research'
                GROUP BY unit HAVING count(*)>3 OR count(DISTINCT reviewer)<>count(*))""").fetchone()[0]
        result = {"simulated_users":USERS,"completed":len(passed),"failure_types":errors,
                  "elapsed_seconds":round(elapsed,3),"successful_http_requests":len(requests),
                  "median_workflow_ms":round(median(durations),2) if durations else None,
                  "p95_workflow_ms":round(quantiles(durations,n=100)[94],2) if len(durations)>1 else None,
                  "median_http_ms":round(median(requests),2) if requests else None,
                  "p95_http_ms":round(quantiles(requests,n=100)[94],2) if len(requests)>1 else None,
                  "synthetic_research_judgments":real,"synthetic_calibration_judgments":calibration,
                  "replication_or_duplicate_violations":violations}
        print(json.dumps(result,indent=2))
        if errors or real != USERS or calibration != USERS or violations:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
