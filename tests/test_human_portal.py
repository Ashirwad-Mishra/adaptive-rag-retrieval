"""Isolated workflow, security, concurrency, and integrity checks for the portal."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.benchmark_data.portal_handoff import stage_handoff
from app.human_portal.db import Store, configure_round, secret_hash
from app.human_portal.imports import put_units, unit
from app.human_portal.interchange import backup_database, export_payload, restore_database, validate_export
from app.human_portal.statistics import agreement, participation
from app.human_portal.web import application

PASSWORD = "test portal password 22"


def record(name, kind="benchmark", partition="demo", expert=False):
    return unit(name, kind, "q-"+name, "version-"+name, partition, "Where is the fictional flag?",
                [{"id":"E1","text":"The fictional flag is on the desk <script>alert(1)</script>."}],
                None, {"artifact_sha256":"a"*64, "private_system":"hidden-system"},
                "factual", "fictional", "easy", expert)


class PortalTest(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.store = Store(self.root / "test.sqlite3")
        self.store.initialize(PASSWORD, demo=True)
        with self.store.db(True) as db:
            configure_round(db,"Test",ethics="Synthetic test ethics fixture",calibration_n=1,workload=3)
        put_units(self.store,[record("cal","calibration"),record("review-a"),record("review-b"),
                              record("expert",expert=True),record("hold",partition="demo")])
        self.store.approve("cal","non_expert",True,"calibration",{"clarity":"clear","direct_support":"yes"},
                           "Synthetic expert-approved key fixture",True)
        self.store.approve("review-a","non_expert",True,"research",None,"Synthetic approval",False)
        self.store.approve("review-b","non_expert",True,"research",None,"Synthetic approval",False)
        self.store.approve("expert","expert",False,"research",None,"Synthetic expert unit",False)
        self.store.change_round_state("open")
        self.review_app = application(self.store,"review")
        self.admin_app = application(self.store,"admin")

    def client(self, admin=False, remote="127.0.0.1"):
        return TestClient(self.admin_app if admin else self.review_app,
                          base_url="http://127.0.0.1",client=(remote,50000))

    def login(self, client, role="student"):
        response = client.post("/api/login",json={"credential": PASSWORD if role=="admin" else self.store.issue_code(role)["code"],
                                                  "admin":role=="admin"})
        self.assertEqual(response.status_code,200,response.text)
        return {"X-CSRF-Token":response.json()["csrf"]}

    def consent(self, client, headers):
        notice = client.get("/api/student").json()["notice_hash"]
        response = client.post("/api/consent",json={"adult":True,"voluntary":True,"notice_hash":notice},headers=headers)
        self.assertTrue(response.json()["consented"])

    def next(self, client, headers):
        response = client.post("/api/student/next",json={},headers=headers)
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def submit(self, client, headers, task, answer=None, rationale=""):
        return client.post(f"/api/task/{task['assignment_id']}/submit",
                           headers=headers,json={"version":task["version"],"answers":
                               answer if answer is not None else {"clarity":"clear","direct_support":"yes"},"rationale":rationale})

    def qualified(self, client):
        headers = self.login(client)
        self.consent(client,headers)
        self.assertTrue(self.submit(client,headers,self.next(client,headers)["task"]).json()["submitted"])
        return headers

    def test_auth_csrf_roles_origin_and_remote_admin(self):
        c = self.client()
        self.assertEqual(c.get("/api/student").status_code,401)
        self.assertEqual(c.get("/api/admin/stats").status_code,404)
        self.assertEqual(c.post("/api/login",json={"credential":"incorrect"}).status_code,401)
        h = self.login(c)
        self.assertEqual(c.post("/api/student/next",json={}).status_code,403)
        self.assertEqual(c.post("/api/student/next",json={},headers={**h,"Origin":"http://evil.example"}).status_code,403)
        self.assertEqual(self.client(True,"192.168.0.2").get("/").status_code,403)
        a = self.client(True)
        self.login(a,"expert")
        self.assertEqual(a.get("/api/admin/stats").status_code,403)
        self.assertEqual(c.get("/api/expert/queue").status_code,404)
        self.assertEqual(c.get("/health").json(),{"status":"ok"})

    def test_consent_and_calibration_gates(self):
        c = self.client()
        h = self.login(c)
        self.assertIsNone(self.next(c,h)["task"])
        notice = c.get("/api/student").json()["notice_hash"]
        r = c.post("/api/consent",headers=h,json={"adult":True,"voluntary":False,"notice_hash":notice})
        self.assertEqual(r.status_code,403)
        self.assertIsNone(self.next(c,h)["task"])
        self.consent(c,h)
        first = self.next(c,h)["task"]
        self.assertEqual(first["stage"],"practice_calibration")
        self.assertNotIn("key",first)
        self.submit(c,h,first,{"clarity":"uncertain","direct_support":"no"})
        self.assertEqual(self.next(c,h)["progress"]["qualification"],"needs_review")
        self.assertIsNone(self.next(c,h)["task"])

    def test_content_boundaries_and_qualification(self):
        c = self.client()
        h = self.qualified(c)
        first = self.next(c,h)["task"]
        self.assertEqual(first["stage"],"evaluation")
        self.assertNotIn("private_system",json.dumps(first))
        self.assertNotIn("provenance",first)
        self.assertEqual(first["evidence"][0]["id"],"E1")
        other = self.client()
        other_headers = self.qualified(other)
        self.assertEqual(self.submit(other,other_headers,first).status_code,404)
        with self.store.db() as db:
            self.assertEqual(db.execute("""SELECT unit FROM assignments WHERE id=?""",(first["assignment_id"],)).fetchone()[0],"review-a")

    def test_autosave_logout_resume_and_pause(self):
        c = self.client()
        code = self.store.issue_code("student")["code"]
        h = {"X-CSRF-Token":c.post("/api/login",json={"credential":code}).json()["csrf"]}
        self.consent(c,h)
        task = self.next(c,h)["task"]
        body = {"version":task["version"],"answers":{"clarity":"uncertain"},"rationale":"Working"}
        self.assertTrue(c.post(f"/api/task/{task['assignment_id']}/save",headers=h,json=body).json()["saved"])
        c.post("/api/logout",headers=h,json={})
        h = {"X-CSRF-Token":c.post("/api/login",json={"credential":code}).json()["csrf"]}
        resumed = self.next(c,h)["task"]
        self.assertEqual(resumed["assignment_id"],task["assignment_id"])
        self.assertEqual(resumed["draft"]["rationale"],"Working")
        self.store.change_round_state("paused")
        self.assertIsNone(self.next(c,h)["task"])
        self.assertEqual(self.submit(c,h,resumed).status_code,403)

    def test_concurrent_submission_is_idempotent(self):
        c = self.client()
        h = self.qualified(c)
        task = self.next(c,h)["task"]
        self.assertFalse(self.submit(c,h,task,{}).json()["submitted"])
        with ThreadPoolExecutor(max_workers=10) as workers:
            responses = list(workers.map(lambda _:self.submit(c,h,task).json(),range(10)))
        self.assertEqual(sum(x.get("already_submitted",False) for x in responses),9)
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM judgments WHERE id=?",(task["assignment_id"],)).fetchone()[0],1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM events WHERE kind='duplicate_submission'").fetchone()[0],9)

    def test_expert_discussion_after_independent_review_and_adjudication(self):
        a = self.client(True)
        h = self.login(a,"expert")
        self.assertEqual(a.get("/api/expert/discussion/expert").status_code,409)
        self.assertEqual([r["id"] for r in a.get("/api/expert/queue").json()["queue"]],["expert"])
        task = a.post("/api/expert/next",headers=h,json={"unit":"expert"}).json()["task"]
        answers = {d["id"]:d["choices"][0]["value"] for d in task["dimensions"]}
        self.assertEqual(self.submit(a,h,task,answers).status_code,400)
        self.assertTrue(self.submit(a,h,task,answers,"Independent technical review.").json()["submitted"])
        discussion = a.get("/api/expert/discussion/expert").json()
        self.assertEqual(len(discussion["prior"]),1)
        for decision in ("accept","revise"):
            r = a.post("/api/expert/adjudicate",headers=h,
                       json={"unit":"expert","decisions":{"disposition":decision},"rationale":"Recorded rationale."})
            self.assertEqual(r.status_code,200,r.text)
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM adjudications").fetchone()[0],2)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM judgments WHERE role='expert'").fetchone()[0],1)

    def test_lease_expiry_and_withdrawal(self):
        c = self.client()
        h = self.qualified(c)
        task = self.next(c,h)["task"]
        with self.store.db(True) as db:
            db.execute("UPDATE assignments SET expires=0 WHERE id=?",(task["assignment_id"],))
        replacement = self.next(c,h)["task"]
        self.assertNotEqual(task["assignment_id"],replacement["assignment_id"])
        self.assertEqual(self.submit(c,h,task).status_code,409)
        self.assertTrue(self.submit(c,h,replacement).json()["submitted"])
        self.assertTrue(c.post("/api/withdraw",headers=h,json={"withdraw":True}).json()["withdrawn"])
        self.assertEqual(c.get("/api/student").status_code,401)
        with self.store.db() as db:
            self.assertEqual(participation(db)["independent_student_judgments"],0)

    def test_approval_restrictions_and_closed_default(self):
        closed = Store(self.root/"inactive.sqlite3")
        closed.initialize(PASSWORD)
        put_units(closed,[record("restricted",partition="restricted"),record("real",partition="train")])
        with self.assertRaisesRegex(Exception,"institutional"):
            closed.change_round_state("open")
        with self.assertRaisesRegex(Exception,"unavailable"):
            closed.approve("restricted","non_expert",True,"research",None,"Reviewed",False)
        with self.assertRaisesRegex(Exception,"expert judgment"):
            self.store.approve("expert","non_expert",True,"research",None,"Reviewed",False)

    def test_exports_integrity_and_restored_database(self):
        c = self.client()
        h = self.qualified(c)
        task = self.next(c,h)["task"]
        self.submit(c,h,task,rationale="=not a formula")
        a = self.client(True)
        self.login(a,"admin")
        payload = a.get("/api/admin/export/json").json()
        self.assertEqual(validate_export(self.store,payload),payload)
        self.assertIn("'=not a formula",a.get("/api/admin/export/csv").text)
        payload["rows"][0]["question_version"]="changed"
        with self.assertRaisesRegex(ValueError,"checksum"):
            validate_export(self.store,payload)
        path=self.root/"saved.sqlite3"
        restored=self.root/"restored.sqlite3"
        backup_database(self.store.path,path)
        backup_database(path,restored)
        with Store(restored).db() as db:
            self.assertEqual(len(export_payload(db)["rows"]),4)
        with self.assertRaises(FileExistsError):
            backup_database(path,restored)
        artifact=self.root/"demo.json"
        artifact.write_text(json.dumps(a.get("/api/admin/export/json").json()),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"Demonstration"):
            stage_handoff(self.store,artifact,self.root/"never.json")

    def test_path_traversal_and_unapproved_static(self):
        c=self.client()
        for path in ("/%2e%2e/.env","/static/.env","/data/research.sqlite3","/.git/config","/ui.js/../../.env"):
            self.assertEqual(c.get(path).status_code,404,path)
        self.assertEqual(c.get("/ui.css").status_code,200)
        self.assertIn("frame-ancestors 'none'",c.get("/").headers["content-security-policy"])

    def test_agreement_handles_complete_missing_and_undefined_designs(self):
        scores=agreement([["yes","yes","yes"],["no","no","no"],["yes"]],3)
        self.assertAlmostEqual(scores["fleiss_kappa"],1)
        self.assertAlmostEqual(scores["krippendorff_nominal_alpha"],1)
        self.assertEqual(scores["ratings"],7)
        missing=agreement([["yes","no"],["yes","yes","no"]],3)
        self.assertIsNone(missing["fleiss_kappa"])
        self.assertIsNotNone(missing["krippendorff_nominal_alpha"])
        self.assertIsNone(agreement([["yes"]],3)["raw_agreement"])


    def test_restored_database_revokes_web_sessions_and_pauses_collection(self):
        client = self.client()
        self.login(client)
        backup = self.root / "source-backup.sqlite3"
        restored = self.root / "restored-paused.sqlite3"
        backup_database(self.store.path, backup)
        restore_database(backup, restored)
        with Store(restored).db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT state FROM rounds WHERE name='Test'").fetchone()[0], "paused")
        self.assertEqual(client.get("/api/student").status_code, 200)

    def test_builtin_demonstration_can_progress_past_calibration(self):
        from app.human_portal.__main__ import demo
        demonstration = Store(self.root / "built-in-demo.sqlite3")
        demonstration.initialize(PASSWORD, demo=True)
        with redirect_stdout(StringIO()):
            demo(demonstration)
        client = TestClient(application(demonstration,"review"),
                            base_url="http://127.0.0.1",client=("127.0.0.1",50000))
        code = demonstration.issue_code("student")["code"]
        headers = {"X-CSRF-Token":client.post("/api/login",json={"credential":code}).json()["csrf"]}
        self.consent(client,headers)
        self.assertTrue(self.submit(client,headers,self.next(client,headers)["task"]).json()["submitted"])
        self.assertEqual(self.next(client,headers)["task"]["stage"],"evaluation")

    def test_lan_host_has_only_reviewer_routes(self):
        lan = application(self.store, "review", ("192.168.9.21",))
        client = TestClient(lan,base_url="http://192.168.9.21:8080",client=("192.168.9.42",58015))
        self.assertEqual(client.get("/health").json(), {"status":"ok"})
        self.assertEqual(client.get("/api/admin/stats").status_code,404)
        self.assertEqual(client.get("/health",headers={"Host":"unapproved.example"}).status_code,403)
        headers = self.login(client)
        self.assertIsNone(self.next(client,headers)["task"])


    def test_named_roles_can_use_word_codes_and_legacy_codes_still_work(self):
        for role, admin in (("student", False), ("expert", True)):
            issued = self.store.issue_code(role)
            words = issued["code"].split("-")
            self.assertEqual(len(words), 6)
            self.assertTrue(all(word.isascii() and word.isalpha() for word in words))
            client = self.client(admin)
            response = client.post("/api/login", json={"credential": "  ".join(words).upper()})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["reviewer"], issued["reviewer_id"])
            wrong_surface = self.client(not admin)
            self.assertEqual(wrong_surface.post("/api/login", json={"credential": issued["code"]}).status_code, 401)
        legacy = "Random_Old-CodeValue19"
        issued = self.store.issue_code("student")
        with self.store.db(True) as db:
            db.execute("UPDATE reviewers SET code_hash=? WHERE id=?", (secret_hash(legacy), issued["reviewer_id"]))
        response = self.client().post("/api/login", json={"credential":legacy})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["reviewer"], issued["reviewer_id"])

    def test_admin_replaces_code_without_losing_reviewer_progress(self):
        issued = self.store.issue_code("student")
        client = self.client()
        response = client.post("/api/login", json={"credential":issued["code"]})
        headers = {"X-CSRF-Token":response.json()["csrf"]}
        self.consent(client, headers)
        original = self.next(client, headers)["task"]
        admin = self.client(True)
        admin_headers = self.login(admin, "admin")
        response = admin.post("/api/admin/reviewers", headers=admin_headers, json={"replace":issued["reviewer_id"]})
        self.assertEqual(response.status_code, 200, response.text)
        replaced = response.json()
        self.assertEqual(replaced["reviewer_id"], issued["reviewer_id"])
        self.assertNotEqual(replaced["code"], issued["code"])
        self.assertEqual(client.get("/api/student").status_code, 401)
        self.assertEqual(client.post("/api/login", json={"credential":issued["code"]}).status_code, 401)
        response = client.post("/api/login", json={"credential":replaced["code"]})
        headers = {"X-CSRF-Token":response.json()["csrf"]}
        self.assertEqual(self.next(client, headers)["task"]["assignment_id"], original["assignment_id"])


    def test_collection_starts_automatically_after_final_required_approval(self):
        a = self.client(True)
        headers = self.login(a, "admin")
        self.store.change_round_state("paused")
        create = a.post("/api/admin/rounds", json={"action":"create","name":"New draft","calibration_n":2}, headers=headers)
        self.assertEqual(create.status_code, 200, create.text)
        current = create.json()["id"]
        data = a.get("/api/admin/rounds").json()
        self.assertEqual(data["readiness"], {"ethics_recorded":False,"calibration_approved":1,
                                             "calibration_required":2,"research_approved":2,"ready":False})
        update = {"action":"update_draft","id":current,"name":"Edited draft","consent":"Approved example.",
                  "ethics":"Synthetic approval reference."}
        self.assertEqual(a.post("/api/admin/rounds", json=update, headers=headers).status_code, 200)
        self.assertEqual(a.post("/api/admin/rounds", json={"action":"open"}, headers=headers).status_code, 409)
        put_units(self.store, [record("cal2","calibration")])
        self.store.approve("cal2","non_expert",True,"calibration",{"clarity":"clear","direct_support":"yes"},
                           "Synthetic approved answers",True)
        ready = a.get("/api/admin/rounds").json()
        self.assertTrue(ready["readiness"]["ready"])
        self.assertEqual(ready["round"]["state"], "open")
        self.assertEqual(self.register(self.client()).status_code, 200)
        self.assertEqual(a.post("/api/admin/rounds", json=update, headers=headers).status_code, 409)
        units = a.get("/api/admin/units?kind=calibration").json()["rows"]
        self.assertTrue(all(row["question"] for row in units))
        self.assertTrue(a.get("/api/admin/unit/cal2").json()["key_options"])

    def register(self, client, name="Example Reviewer", pin="4729"):
        return client.post("/api/register", json={"name":name,"pin":pin,"notice_acknowledged":True})

    def test_global_expert_code_rotation_revocation_and_account_isolation(self):
        admin = self.client(True)
        headers = self.login(admin, "admin")
        path = "/api/admin/expert-access"
        first_code = "First Study Code 4821"
        second_code = "Second Study Code 3854"
        payload = {"role": "expert", "name": "Expert One", "pin": "4567", "notice_acknowledged": True}
        expert = self.client(True)
        student = self.client()
        self.assertEqual(expert.post("/api/register", json={**payload, "expert_code": first_code}).status_code, 403)
        self.assertEqual(admin.post(path, json={"action": "set", "code": first_code}).status_code, 403)
        self.assertEqual(admin.post(path, headers=headers, json={"action": "set", "code": "short"}).status_code, 400)
        self.assertEqual(admin.post(path, headers=headers, json={"action": "set", "code": first_code}).json(),
                         {"configured": True})
        with self.store.db() as db:
            record = db.execute("SELECT value FROM settings WHERE key='expert_access'").fetchone()[0]
            self.assertNotIn(first_code, record)
            self.assertEqual(set(json.loads(record)), {"salt", "rounds", "hash"})
            self.assertNotIn(first_code, json.dumps(export_payload(db)))
        self.assertEqual(student.get(path).status_code, 404)
        self.assertEqual(student.post("/api/register", json={**payload, "expert_code": first_code}).status_code, 403)
        self.assertNotIn(first_code, student.get("/ui.js").text)
        self.assertEqual(expert.post("/api/register", json={**payload, "expert_code": "Incorrect expert code"}).status_code, 403)
        registered = expert.post("/api/register", json={**payload, "expert_code": first_code})
        self.assertEqual(registered.status_code, 200, registered.text)
        self.assertEqual(registered.json()["role"], "expert")
        self.assertEqual(expert.get(path).status_code, 403)
        second = self.client(True)
        second_payload = {**payload, "name": "Expert Two"}
        other = second.post("/api/register", json={**second_payload, "expert_code": first_code})
        self.assertEqual(other.status_code, 200, other.text)
        self.assertNotEqual(other.json()["reviewer"], registered.json()["reviewer"])
        self.assertTrue(admin.post(path, headers=headers, json={"action": "set", "code": second_code}).json()["configured"])
        third = self.client(True)
        third_payload = {**payload, "name": "Expert Three"}
        self.assertEqual(third.post("/api/register", json={**third_payload, "expert_code": first_code}).status_code, 403)
        self.assertEqual(third.post("/api/register", json={**third_payload, "expert_code": second_code}).status_code, 200)
        self.assertEqual(admin.post(path, headers=headers, json={"action": "revoke"}).json(), {"configured": False})
        self.assertEqual(third.post("/api/register", json={**third_payload, "expert_code": second_code}).status_code, 403)
        self.assertEqual(expert.get("/api/me").json()["role"], "expert")
        signed_in = self.client(True).post("/api/login", json={"name": payload["name"], "pin": payload["pin"]})
        self.assertEqual(signed_in.json()["reviewer"], registered.json()["reviewer"])
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM settings WHERE key='expert_access'").fetchone()[0], 0)
            self.assertNotIn(first_code, "\n".join(db.iterdump()))
            self.assertNotIn(second_code, "\n".join(db.iterdump()))

    def test_enabled_collection_and_reviewer_progress_survive_application_restart(self):
        client = self.client()
        registered = self.register(client).json()
        headers = {"X-CSRF-Token": registered["csrf"]}
        self.consent(client, headers)
        practice = self.next(client, headers)["task"]
        self.assertTrue(self.submit(client, headers, practice).json()["submitted"])
        task = self.next(client, headers)["task"]
        self.assertTrue(client.post("/api/logout", json={}, headers=headers).json()["logged_out"])

        reopened = application(Store(self.store.path), "review")
        with TestClient(reopened, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as returning:
            signed_in = returning.post("/api/login", json={"name": "Example Reviewer", "pin": "4729"})
            self.assertEqual(signed_in.status_code, 200, signed_in.text)
            current = returning.get("/api/student").json()
            self.assertEqual(current["state"], "open")
            self.assertTrue(current["progress"]["qualified"])
            resumed = self.next(returning, {"X-CSRF-Token": signed_in.json()["csrf"]})["task"]
            self.assertEqual(resumed["assignment_id"], task["assignment_id"])

    def test_experts_automatically_assign_skip_resume_and_submit_independently(self):
        self.store.set_expert_code("Shared expert fixture 7582")
        extra = record("expert-z", expert=True)
        put_units(self.store, [extra])
        self.store.approve("expert-z", "expert", False, "research", None, "Synthetic expert unit", False)
        client = self.client(True)
        signup = {"role": "expert", "name": "Research Expert", "pin": "9317", "notice_acknowledged": True,
                  "expert_code": "Shared expert fixture 7582"}
        result = client.post("/api/register", json=signup)
        self.assertEqual(result.status_code, 200, result.text)
        headers = {"X-CSRF-Token": result.json()["csrf"]}
        endpoint = "/api/expert/next"
        first = client.post(endpoint, json={}, headers=headers).json()["task"]
        self.assertEqual(first["stage"], "expert")
        self.assertTrue({"technical", "sufficiency"} <= {dimension["id"] for dimension in first["dimensions"]})
        self.assertTrue(client.post(f"/api/task/{first['assignment_id']}/skip", json={}, headers=headers).json()["skipped"])
        second = client.post(endpoint, json={}, headers=headers).json()["task"]
        self.assertNotEqual(first["assignment_id"], second["assignment_id"])
        base = f"/api/task/{second['assignment_id']}"
        answers = {d["id"]: d["choices"][0]["value"] for d in second["dimensions"]}
        draft = {"version": second["version"], "answers": answers, "rationale": "Independent expert judgment."}
        self.assertTrue(client.post(base + "/save", json=draft, headers=headers).json()["saved"])
        self.assertTrue(client.post("/api/logout", json={}, headers=headers).json()["logged_out"])
        result = client.post("/api/login", json={"name": signup["name"], "pin": signup["pin"]})
        headers = {"X-CSRF-Token": result.json()["csrf"]}
        resumed = client.post(endpoint, json={}, headers=headers).json()["task"]
        self.assertEqual(resumed["assignment_id"], second["assignment_id"])
        self.assertEqual(resumed["draft"]["rationale"], draft["rationale"])
        self.assertTrue(client.post(base + "/submit", json=draft, headers=headers).json()["submitted"])
        self.assertTrue(client.post(base + "/submit", json=draft, headers=headers).json()["already_submitted"])
        self.assertIsNone(client.post(endpoint, json={}, headers=headers).json()["task"])
        self.assertEqual(client.get("/api/expert/queue").json()["reviewed"], ["expert-z"])
        other = self.client(True)
        other_headers = self.login(other, "expert")
        other_task = other.post(endpoint, json={"unit": "expert-z"}, headers=other_headers).json()["task"]
        self.assertNotEqual(other_task["assignment_id"], second["assignment_id"])
        self.assertTrue(self.submit(other, other_headers, other_task, answers, "Separate expert review.").json()["submitted"])
        self.store.change_round_state("paused")
        self.assertIsNone(client.post(endpoint, json={}, headers=headers).json()["task"])
        self.assertEqual(self.client(True).post("/api/register", json={**signup, "name": "Another Expert"}).status_code, 409)
        with self.store.db() as db:
            rows = db.execute("SELECT reviewer,role,purpose FROM judgments").fetchall()
            self.assertEqual(len({row["reviewer"] for row in rows}), 2)
            self.assertEqual([(row["role"], row["purpose"]) for row in rows], [("expert", "expert")] * 2)

    def test_name_pin_self_registration_roles_duplicates_and_reset(self):
        first = self.client()
        result = self.register(first)
        self.assertEqual(result.status_code, 200, result.text)
        account = result.json()["reviewer"]
        headers = {"X-CSRF-Token":result.json()["csrf"]}
        self.assertNotIn("name", result.json())
        self.assertEqual(self.register(self.client(), "  EXAMPLE Reviewer  ").status_code, 409)
        self.assertEqual(self.register(self.client(), pin="777").status_code, 400)
        self.assertEqual(self.register(self.client(), pin="4728").status_code, 200)
        self.assertEqual(self.client().post("/api/login",json={"name":"Example Reviewer","pin":"0000"}).status_code,401)
        status = first.get("/api/student").json()
        denied = first.post("/api/consent",headers=headers,
                            json={"adult":False,"voluntary":True,"notice_hash":status["notice_hash"]})
        self.assertEqual(denied.status_code, 403)
        self.assertIsNone(self.next(first,headers)["task"])
        self.consent(first,headers)
        self.assertTrue(self.submit(first,headers,self.next(first,headers)["task"]).json()["submitted"])
        admin = self.client(True)
        admin_headers = self.login(admin,"admin")
        self.assertEqual(admin.post("/api/admin/reviewers",headers=admin_headers,
                                   json={"reviewer":account,"new_role":"expert"}).status_code,200)
        self.assertEqual(first.get("/api/student").status_code,401)
        self.assertEqual(admin.post("/api/admin/reviewers",headers=admin_headers,
                                   json={"reset":account,"pin":"3908"}).status_code,200)
        expert = self.client(True)
        self.assertEqual(expert.post("/api/login",json={"name":"Example Reviewer","pin":"4729"}).status_code,401)
        self.assertEqual(expert.post("/api/login",json={"name":"example reviewer","pin":"3908"}).json()["reviewer"],account)
        self.assertNotIn("Example Reviewer",admin.get("/api/admin/export/json").text)
        self.assertNotIn("3908",admin.get("/api/admin/export/csv").text)

    def test_skip_resumes_next_and_workload_setting_no_longer_caps_reviews(self):
        client=self.client()
        result=self.register(client)
        headers={"X-CSRF-Token":result.json()["csrf"]}
        self.consent(client,headers)
        self.assertTrue(self.submit(client,headers,self.next(client,headers)["task"]).json()["submitted"])
        put_units(self.store,[record("review-c"),record("review-d")])
        self.store.change_round_state("paused")
        self.store.approve("review-c","non_expert",True,"research",None,"Fictional",False)
        self.store.approve("review-d","non_expert",True,"research",None,"Fictional",False)
        self.store.change_round_state("open")
        with self.store.db(True) as db:
            db.execute("UPDATE rounds SET workload=1")
        task=self.next(client,headers)["task"]
        skipped=client.post(f"/api/task/{task['assignment_id']}/skip",headers=headers,json={})
        self.assertTrue(skipped.json()["skipped"])
        next_task=self.next(client,headers)["task"]
        self.assertNotEqual(next_task["assignment_id"],task["assignment_id"])
        self.assertEqual(self.next(client,headers)["task"]["assignment_id"],next_task["assignment_id"])
        for _ in range(3):
            self.assertTrue(self.submit(client,headers,self.next(client,headers)["task"]).json()["submitted"])
        self.assertEqual(self.next(client,headers)["progress"]["completed"],3)

    def test_bulk_approval_is_atomic_and_review_coverage_prioritizes_uncovered(self):
        a=self.client(True)
        admin=self.login(a,"admin")
        invalid=a.post("/api/admin/approval/bulk",headers=admin,json={"units":["hold","expert"],
                       "reviewed_exact_content":True,"notes":"Synthetic permissions reviewed."})
        self.assertEqual(invalid.status_code,409)
        with self.store.db() as db:
            self.assertIsNone(db.execute("SELECT share FROM approvals WHERE unit='hold'").fetchone())
        valid=a.post("/api/admin/approval/bulk",headers=admin,json={"units":["hold"],
                     "reviewed_exact_content":True,"notes":"Synthetic permissions reviewed."})
        self.assertEqual(valid.json()["approved"],1)
        one=self.client()
        one_headers=self.qualified(one)
        first=self.next(one,one_headers)["task"]
        self.submit(one,one_headers,first)
        two=self.client()
        two_headers=self.qualified(two)
        second=self.next(two,two_headers)["task"]
        with self.store.db() as db:
            ids=[db.execute("SELECT unit FROM assignments WHERE id=?",(task["assignment_id"],)).fetchone()[0]
                 for task in (first,second)]
        self.assertNotEqual(*ids)
        stats = a.get("/api/admin/stats").json()
        self.assertEqual(stats["review_distribution"], {"0":2,"1":1,"2":0,"3":0})
        self.assertEqual(len(stats["recent_responses"]), 1)
        self.assertEqual(stats["recent_responses"][0]["answers"], {"clarity":"clear", "direct_support":"yes"})
        self.assertEqual(stats["recent_responses"][0]["role"], "student")

    def test_research_lan_name_pin_requires_https_and_demo_data_are_isolated(self):
        real=Store(self.root/"research-tls.sqlite3")
        real.initialize(PASSWORD)
        self.assertFalse(real.path.samefile(self.store.path))
        lan=application(real,"review",("192.168.9.21",))
        client=TestClient(lan,base_url="http://192.168.9.21:8080",client=("192.168.9.42",58015))
        self.assertEqual(self.register(client).status_code,403)
        client=TestClient(lan,base_url="https://192.168.9.21:8080",client=("192.168.9.42",58015))
        self.assertEqual(self.register(client).status_code,409)
        with real.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reviewers").fetchone()[0],0)
        self.assertEqual(self.register(self.client()).status_code,200)



    def test_old_pending_assignment_cannot_duplicate_judgment_across_sessions(self):
        c=self.client()
        h=self.qualified(c)
        first=self.next(c,h)["task"]
        with self.store.db() as db:
            initial=db.execute("SELECT round FROM assignments WHERE id=?",(first["assignment_id"],)).fetchone()[0]
        self.store.change_round_state("paused")
        with self.store.db(True) as db:
            configure_round(db,"Second study",ethics="Synthetic fixture",calibration_n=1)
        self.store.change_round_state("open")
        self.consent(c,h)
        self.submit(c,h,self.next(c,h)["task"])
        current=self.next(c,h)["task"]
        self.assertEqual(first["version"],current["version"])
        self.assertTrue(self.submit(c,h,current).json()["submitted"])
        self.store.change_round_state("paused")
        with self.store.db(True) as db:
            db.execute("UPDATE settings SET value=? WHERE key='round'",(initial,))
        self.store.change_round_state("open")
        self.assertTrue(self.submit(c,h,first).json()["already_submitted"])
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM judgments WHERE purpose='research'").fetchone()[0],1)

    def test_phase5a_database_migration_keeps_legacy_judgments(self):
        c=self.client()
        h=self.qualified(c)
        self.assertTrue(self.submit(c,h,self.next(c,h)["task"]).json()["submitted"])
        with self.store.db(True) as db:
            db.execute("DROP TABLE reviewer_logins")
            db.execute("DROP TABLE eligibility_attestations")
            count=db.execute("SELECT COUNT(*) FROM judgments").fetchone()[0]
        self.store.migrate()
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM judgments").fetchone()[0],count)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reviewer_logins").fetchone()[0],0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM eligibility_attestations").fetchone()[0],0)
        self.assertTrue(c.get("/api/student").json()["consent_required"])


class PasswordSetupTests(unittest.TestCase):
    def test_initializer_reprompts_for_short_password_and_mismatch(self):
        from app.human_portal.__main__ import prompt_admin_password
        attempts = ("short", "first valid example", "different example", "final valid example", "final valid example")
        with patch("app.human_portal.__main__.getpass", side_effect=attempts) as getpass:
            with redirect_stderr(StringIO()) as messages:
                self.assertEqual(prompt_admin_password(), "final valid example")
            self.assertEqual(getpass.call_count, 5)
        self.assertIn("at least 12 characters", messages.getvalue())
        self.assertIn("passwords do not match", messages.getvalue())

    def test_initializer_reports_cancellation_without_traceback(self):
        from app.human_portal.__main__ import prompt_admin_password
        with patch("app.human_portal.__main__.getpass", side_effect=EOFError):
            with self.assertRaisesRegex(SystemExit, "setup cancelled"):
                prompt_admin_password()

    def test_short_password_leaves_no_database_file(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "uninitialized.sqlite3")
            with self.assertRaisesRegex(ValueError, "at least 12 characters"):
                store.initialize("short")
            self.assertFalse(store.path.exists())
