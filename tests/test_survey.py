"""Isolated tests for continuous validation, duplicate protection and exports."""

from http.cookiejar import MozillaCookieJar
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.human_portal.__main__ import survey_demo
from app.human_portal.db import Store
from app.human_portal.imports import put_units, unit
from app.human_portal.interchange import restore_database
from app.human_portal.web import application


PASSWORD = "fictional administrator fixture"
SURVEY = "/api/survey"
ADMIN = "/api/survey-admin/"
PIN = "074192"


def record(key, *, prepared=True, locked=False, partition="train"):
    return unit(key, "answer", "question-" + key, "q-v1", partition, f"What is the color of the fictional {key}?",
                [{"id": "E1", "text": "It is yellow."}],
                {"status": "answered", "claims": [{"text": "Yellow.", "evidence_ids": ["E1"]}], "unresolved": []},
                {"artifact_sha256": "a" * 64, "mapped_jobs": [{"system": "private-dense"}],
                 "origin": {"validation_shareable": prepared}}, "single_document", expert_locked=locked)


def submission(item, comment=""):
    return {"submission_id": item["submission_id"], "comment": comment,
            "answers": {dim["id"]: dim["choices"][0]["value"] for dim in item["dimensions"]}}


class SurveyTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "research.sqlite3")
        self.store.initialize(PASSWORD)
        put_units(self.store, [record("sign"), record("flag", locked=True), record("private", prepared=False),
                               record("withheld", partition="restricted")])
        self.review = self.reviewer_client()
        self.admin = TestClient(application(self.store, "admin", survey=True),
                                base_url="http://127.0.0.1", client=("127.0.0.1", 42000))
        login = self.admin.post("/api/login", json={"admin": True, "credential": PASSWORD})
        self.assertEqual(login.status_code, 200)
        self.headers = {"X-CSRF-Token": login.json()["csrf"]}

    def reviewer_client(self, store=None):
        return TestClient(application(store or self.store, "review", {"192.168.0.3"}, survey=True),
                          base_url="https://192.168.0.3", client=("192.168.0.8", 42000))

    def sign_in(self, name="Sample Reviewer", pin=PIN, exp="First-year student", client=None):
        client = client or self.review
        response = client.post(SURVEY + "/enter", json={"name": name, "pin": pin, "experience": exp})
        if response.is_success:
            client.headers["X-CSRF-Token"] = response.json()["csrf"]
        return response

    def next_item(self, client=None, **extras):
        client = client or self.review
        response = client.post(SURVEY + "/next", json=extras)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["item"]

    def test_single_entry_six_digit_pin_and_continuous_availability(self):
        self.assertEqual(self.review.post("/api/register", json={}).status_code, 404)
        self.assertEqual(self.review.post("/api/login", json={}).status_code, 404)
        self.assertEqual(self.admin.post(ADMIN + "settings", json={}, headers=self.headers).status_code, 404)
        self.assertEqual(self.admin.post(ADMIN + "sharing", json={}, headers=self.headers).status_code, 404)
        self.assertEqual(self.admin.post(ADMIN + "expert-code", json={}, headers=self.headers).status_code, 404)
        self.assertEqual(self.review.get(ADMIN + "results").status_code, 404)
        remote = TestClient(self.admin.app, base_url="http://127.0.0.1", client=("192.168.0.8", 42000))
        self.assertEqual(remote.get("/").status_code, 403)
        self.assertIn("voluntary", self.review.get(SURVEY + "/notice").json()["notice"])
        self.assertEqual(self.review.post(SURVEY + "/next", json={}).status_code, 401)
        self.assertEqual(self.sign_in(pin="7419").status_code, 400)
        self.assertEqual(self.sign_in(pin="0741920").status_code, 400)
        self.assertEqual(self.sign_in(exp="").status_code, 400)
        self.assertEqual(self.sign_in().status_code, 200)
        item = self.next_item()
        self.assertNotIn("private-dense", json.dumps(item))
        self.assertNotIn("evaluation_unit_id", item)
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM approvals").fetchone()[0], 0)
            row = db.execute("SELECT pin_record FROM reviewer_logins").fetchone()
            self.assertEqual(set(json.loads(row["pin_record"])), {"salt", "rounds", "hash"})

    def test_next_experience_and_idempotency_across_restart(self):
        registered = self.sign_in().json()
        first = self.next_item()
        body = submission(first, "=Example comment")
        self.assertTrue(self.review.post(SURVEY + "/submit", json=body).json()["submitted"])
        self.assertTrue(self.review.post(SURVEY + "/submit", json=body).json()["already_submitted"])
        self.assertEqual(self.review.post(SURVEY + "/submit", json={**body, "comment": "different"}).status_code, 409)
        self.assertTrue(self.review.post(SURVEY + "/finish", json={}).json()["finished"])

        with self.reviewer_client(Store(self.store.path)) as returning:
            identity = self.sign_in(name="sample reviewer", exp="One semester", client=returning).json()
            self.assertEqual(identity["reviewer"], registered["reviewer"])
            second = self.next_item(returning)
            self.assertNotEqual(first["question"], second["question"])
            self.assertEqual(returning.post(SURVEY + "/submit", json=submission(second)).status_code, 200)
            self.assertIsNone(self.next_item(returning))

        summary = self.admin.get(ADMIN + "results").json()
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["by_question"], {"question-sign": 1, "question-flag": 1})
        self.assertEqual(summary["by_system"], {"private-dense": 2})
        self.assertEqual(summary["reviewers"], [{"reviewer_id": registered["reviewer"], "experience": "One semester"}])
        self.assertIn("private-dense", summary["system_ratings"])
        exported = self.admin.get(ADMIN + "export/json").json()["responses"]
        self.assertEqual({item["experience"] for item in exported}, {"First-year student", "One semester"})
        csv = self.admin.get(ADMIN + "export/csv").text
        self.assertIn("'=Example comment", csv)
        self.assertIn(registered["reviewer"], csv)
        self.assertNotIn("Sample Reviewer", csv)

    def test_persistent_cookie_resumes_current_item_and_finish_is_device_local(self):
        login = self.sign_in()
        identity = login.json()
        pending = self.next_item()
        cookie = next(iter(self.review.cookies.jar))
        self.assertEqual(cookie.name, "portal_survey")
        self.assertFalse(cookie.discard)
        self.assertIsNotNone(cookie.expires)
        self.assertTrue(cookie.secure)
        self.assertIn("httponly", login.headers["set-cookie"].lower())
        self.assertIn("samesite=strict", login.headers["set-cookie"].lower())
        jar_path = str(self.store.path.parent / "cookies.txt")
        saved = MozillaCookieJar(jar_path)
        saved.set_cookie(cookie)
        saved.save()
        self.review.close()

        with self.reviewer_client(Store(self.store.path)) as reopened, self.reviewer_client() as other:
            persisted = MozillaCookieJar(jar_path)
            persisted.load()
            for item in persisted:
                reopened.cookies.jar.set_cookie(item)
            self.assertEqual(other.get(SURVEY + "/me").status_code, 401)
            self.assertEqual(self.sign_in(client=other).json()["reviewer"], identity["reviewer"])
            self.assertNotEqual(other.cookies.get(cookie.name), cookie.value)
            current = reopened.get(SURVEY + "/me").json()
            self.assertEqual(current, {"reviewer": identity["reviewer"], "csrf": identity["csrf"]})
            reopened.headers["X-CSRF-Token"] = current["csrf"]
            restored = self.next_item(reopened, resume=pending["submission_id"])
            self.assertEqual(restored, pending)
            self.assertEqual(reopened.post(SURVEY + "/submit", json=submission(restored)).status_code, 200)
            self.assertNotEqual(self.next_item(other, resume=pending["submission_id"])["question"], pending["question"])
            self.assertTrue(reopened.post(SURVEY + "/finish", json={}).json()["finished"])
            self.assertEqual(reopened.get(SURVEY + "/me").status_code, 401)
            reopened.cookies.jar.set_cookie(cookie)
            self.assertEqual(reopened.get(SURVEY + "/me").status_code, 401)
            self.assertEqual(other.get(SURVEY + "/me").status_code, 200)
            other_cookie = next(iter(other.cookies.jar))
            with patch("app.human_portal.db.now", return_value=other_cookie.expires + 1):
                self.assertEqual(other.get(SURVEY + "/me").status_code, 401)
        self.assertEqual(self.admin.get(ADMIN + "results").json()["total"], 1)

    def test_browser_login_and_submit_redirect_to_read_only_current_question(self):
        start = self.review.post(SURVEY + "/enter?view=1",
                                 json={"name": "Sample Reviewer", "pin": PIN, "experience": "Test reviewer"},
                                 follow_redirects=False)
        self.assertEqual(start.status_code, 303)
        self.assertIn("Max-Age=2592000", start.headers["set-cookie"])
        self.assertIn("Secure", start.headers["set-cookie"])
        self.assertEqual(start.headers["location"], SURVEY + "/current")
        current = self.review.get(start.headers["location"]).json()
        self.assertTrue(current["ready"])
        self.review.headers["X-CSRF-Token"] = current["csrf"]
        for _ in range(3):
            self.assertEqual(self.review.get(SURVEY + "/current").json(), current)
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM survey_offers").fetchone()[0], 1)
        body = submission(current["item"])
        sent = self.review.post(SURVEY + "/submit?view=1", json=body, follow_redirects=False)
        self.assertEqual(sent.status_code, 303)
        updated = self.review.get(sent.headers["location"]).json()
        self.assertNotEqual(updated["item"]["question"], current["item"]["question"])
        self.assertEqual(self.review.post(SURVEY + "/submit?view=1", json=body).json(), updated)
        with self.reviewer_client(Store(self.store.path)) as reopened:
            reopened.cookies.update(self.review.cookies)
            self.assertEqual(reopened.get(SURVEY + "/current").json(), updated)
        self.assertEqual(self.admin.get(ADMIN + "results").json()["total"], 1)
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM survey_offers").fetchone()[0], 1)

    def test_cloudflare_host_rewrite_preserves_origin_csrf_and_secure_cookie(self):
        public = "https://survey-one.trycloudflare.com"
        app = application(self.store, "review", survey=True, public_origin=public)
        forwarding = {"Host": "127.0.0.1:8080", "X-Forwarded-Proto": "https",
                      "CF-Connecting-IP": "203.0.113.52", "CF-Ray": "test-ray-DEL"}
        browser = TestClient(app, base_url=public, client=("127.0.0.1", 42000), headers=forwarding)
        credentials = {"name": "Sample Reviewer", "pin": PIN, "experience": "Test"}
        self.assertEqual(browser.post(SURVEY + "/enter", json=credentials).status_code, 403)
        self.assertEqual(browser.post(SURVEY + "/enter", json=credentials,
                                      headers={"Origin": "https://survey-two.trycloudflare.com"}).status_code, 403)
        browser.headers["Origin"] = public
        self.assertEqual(browser.post(SURVEY + "/enter", json=credentials,
                                      headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
        signed_in = browser.post(SURVEY + "/enter?view=1", json=credentials, follow_redirects=False)
        self.assertEqual(signed_in.status_code, 303)
        self.assertIn("Secure", signed_in.headers["set-cookie"])
        identity = browser.get(signed_in.headers["location"]).json()
        body = submission(identity["item"])
        self.assertEqual(browser.post(SURVEY + "/submit?view=1", json=body).status_code, 403)
        browser.headers["X-CSRF-Token"] = identity["csrf"]
        self.assertEqual(browser.post(SURVEY + "/submit?view=1", json=body).status_code, 200)
        refreshed = browser.get(SURVEY + "/current").json()
        self.assertNotEqual(refreshed["item"]["submission_id"], identity["item"]["submission_id"])
        self.assertEqual(self.admin.get(ADMIN + "results").json()["total"], 1)
        self.assertEqual(browser.get(ADMIN + "export/json").status_code, 404)
        self.assertEqual(browser.get("/research.sqlite3").status_code, 404)
        self.assertEqual(browser.post(SURVEY + "/finish", json={}).status_code, 200)
        self.assertEqual(browser.get(SURVEY + "/current").status_code, 401)

        self.assertEqual(self.admin.get(ADMIN + "results", headers=forwarding).status_code, 403)
        self.assertEqual(self.admin.get(ADMIN + "export/json").status_code, 200)
        remote = TestClient(app, base_url=public, client=("192.168.0.8", 42000), headers=forwarding)
        self.assertEqual(remote.post(SURVEY + "/enter", json=credentials, headers={"Origin": public}).status_code, 403)
        local = TestClient(app, base_url="http://127.0.0.1:8080", client=("127.0.0.1", 42000))
        self.assertEqual(local.post(SURVEY + "/enter", json=credentials).status_code, 200)

    def test_skip_and_less_reviewed_items_take_priority_for_everyone(self):
        self.assertEqual(self.sign_in().status_code, 200)
        first = self.next_item()
        second = self.next_item(previous=first["submission_id"])
        self.assertNotEqual(first["question"], second["question"])
        self.assertEqual(self.review.post(SURVEY + "/submit", json=submission(first)).status_code, 409)
        self.assertEqual(self.review.post(SURVEY + "/submit", json=submission(second)).status_code, 200)
        with self.reviewer_client() as other:
            self.assertEqual(self.sign_in("Different Reviewer", exp="Faculty", client=other).status_code, 200)
            prioritised = self.next_item(other)
            self.assertEqual(prioritised["question"], first["question"])
            self.assertEqual(other.post(SURVEY + "/submit", json=submission(second)).status_code, 404)
            self.assertEqual(other.post(SURVEY + "/submit", json=submission(prioritised)).status_code, 200)
            self.assertEqual(self.next_item(other)["question"], second["question"])

    def test_backup_restore_and_demo_are_separate(self):
        self.assertEqual(self.sign_in().status_code, 200)
        item = self.next_item()
        self.assertEqual(self.review.post(SURVEY + "/submit", json=submission(item)).status_code, 200)
        backup = self.admin.post(ADMIN + "backup", json={}, headers=self.headers)
        self.assertEqual(backup.status_code, 200, backup.text)
        restored = Store(restore_database(backup.json()["file"], self.store.path.parent / "restored.sqlite3"))
        with self.reviewer_client(restored) as client:
            self.assertEqual(self.sign_in(client=client).status_code, 200)
            self.assertNotEqual(self.next_item(client)["question"], item["question"])
        download = self.admin.post(ADMIN + "backup", headers=self.headers, json={"download": True})
        self.assertTrue(download.content.startswith(b"SQLite format 3"))
        self.assertIn("attachment", download.headers["content-disposition"])
        demo = Store(self.store.path.parent / "demo.sqlite3")
        demo.initialize(PASSWORD, demo=True)
        survey_demo(demo)
        with self.reviewer_client(demo) as client:
            self.assertEqual(self.sign_in(client=client).status_code, 200)
            self.assertIn("fictional", self.next_item(client)["question"])
        with demo.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM survey_responses").fetchone()[0], 0)

    def test_two_offers_cannot_create_two_responses_for_the_same_version(self):
        with self.store.db(True) as db:
            db.execute("DELETE FROM units WHERE id='flag'")
        self.assertEqual(self.sign_in().status_code, 200)
        first = self.next_item()
        second = self.next_item()
        self.assertEqual(second["question"], first["question"])
        self.assertTrue(self.review.post(SURVEY + "/submit", json=submission(first)).json()["submitted"])
        result = self.review.post(SURVEY + "/submit", json=submission(second)).json()
        self.assertTrue(result["already_submitted"])
        self.assertEqual(self.admin.get(ADMIN + "results").json()["total"], 1)
