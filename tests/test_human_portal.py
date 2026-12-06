"""Isolated workflow, security, concurrency, and integrity checks for the portal."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from fastapi.testclient import TestClient

from app.benchmark_data.portal_handoff import stage_handoff
from app.human_portal.db import Store, configure_round
from app.human_portal.imports import put_units, unit
from app.human_portal.interchange import backup_database, export_payload, validate_export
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
        r = c.post("/api/consent",headers=h,json={"adult":False,"voluntary":True,"notice_hash":notice})
        self.assertEqual(r.status_code,403)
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
