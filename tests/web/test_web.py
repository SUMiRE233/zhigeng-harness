from contextlib import contextmanager
import http.client
import json
from pathlib import Path
from queue import Queue
import sqlite3
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_app.web import WebApp, LocalServer, main
from byte_app.workbench import Index, now
from byte_app.resume import EvidenceStub
from byte_app.resume_cli import application


class WebTests(unittest.TestCase):
    def setUp(self):
        root = ROOT / ".coordination/runtime"
        root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=root)
        self.runtime = Path(self.temp.name) / "web"
        self.transcript = []

    def tearDown(self):
        evidence = ROOT / ".coordination/runtime/T14-http-evidence"
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / (self._testMethodName + ".json")).write_text(json.dumps(self.transcript, ensure_ascii=False, indent=2), encoding="utf8")
        self.temp.cleanup()

    @contextmanager
    def server(self, mode="stub", factory=None):
        queue = Queue()
        def serve():
            app = WebApp(self.runtime, mode=mode, factory=factory)
            server = LocalServer(("127.0.0.1", 0), app)
            queue.put(server)
            try: server.serve_forever(poll_interval=.01)
            finally: server.server_close(); app.index.db.close()
        thread = Thread(target=serve)
        thread.start()
        self.http = queue.get(timeout=5)
        self.port = self.http.server_port
        self.origin = f"http://127.0.0.1:{self.port}"
        self.token = None
        try:
            status, value, headers = self.request("GET", "/api/state")
            self.assertEqual(status, 200)
            self.token = value["token"]
            yield
        finally:
            self.http.shutdown(); thread.join(timeout=5)
            self.assertFalse(thread.is_alive())

    def request(self, method, path, data=None, headers=None):
        body = json.dumps(data).encode() if data is not None else None
        supplied = {}
        if method == "POST": supplied = {"Origin": self.origin, "X-Byte-Token": self.token or "", "Content-Type": "application/json"}
        supplied.update(headers or {})
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(method, path, body=body, headers=supplied)
        response = connection.getresponse()
        raw, code, response_headers = response.read(), response.status, dict(response.getheaders())
        connection.close()
        value = json.loads(raw) if response_headers.get("Content-Type", "").startswith("application/json") else raw.decode("utf8")
        retained = {k:v for k,v in value.items() if k != "token"} if isinstance(value,dict) else value
        self.transcript.append({"method": method, "path": path, "payload": data, "status": code, "result": retained})
        (self.runtime / "http-test-transcript.json").write_text(json.dumps(self.transcript, ensure_ascii=False, indent=2), encoding="utf8")
        return code, value, response_headers

    def post(self, action, data):
        code, value, headers = self.request("POST", "/api/" + action, data)
        self.assertEqual(code, 200)
        return value

    def prepare(self):
        self.assertEqual(self.post("import", {"title":"PRIVATE TITLE", "text":"PRIVATE BODY <img src=x onerror=alert(1)> 本人合成参数尚未确定。", "confirmed":True})["status"], "published")
        original = self.post("ask", {"question":"PRIVATE QUESTION 本人参数是多少？"})
        self.assertEqual(original["status"], "saved")
        issue = self.post("create", {"record_id":original["record_id"], "gap":"PRIVATE GAP 本人参数待明确"})["issue_id"]
        self.assertEqual(self.post("confirm", {"issue_id":issue,"statement":"本人合成设为17，不代表组织批准"})["status"], "input_recorded")
        return original, issue

    def publish(self, issue):
        value = self.post("publish", {"issue_id":issue,"title":"本人合成补充","text":"本人合成场景内参数设为17，不是组织批准。","confirmed":True})
        self.assertEqual(value["status"], "publication_linked")

    def test_full_http_flow_and_same_workspace_reopen(self):
        with self.server():
            original, issue = self.prepare()
            self.assertEqual(self.post("resume", {"issue_id":issue,"new_attempt":False})["model_calls"], 0)
            self.publish(issue)
            value = self.post("resume", {"issue_id":issue,"new_attempt":False})
            self.assertEqual(value["status"], "completed")
            self.assertEqual(value["model_calls"], 1)
            new_id = value["answer"]["record_id"]
            self.assertEqual(self.post("resume", {"issue_id":issue,"new_attempt":False})["model_calls"], 0)
            compared = self.post("compare", {"issue_id":issue})
            self.assertEqual(compared["old"]["record_id"], original["record_id"])
            self.assertEqual(compared["new"]["record_id"], new_id)
            self.assertEqual(len(compared["added_citations"]), 1)
            index = next(i for i,r in enumerate(compared["new"]["citations"]) if r in compared["added_citations"])
            source = self.post("citation", {"record_id":new_id,"index":index})
            self.assertIn("17", source["source"]["paragraph"]["text"])
        with self.server():
            state = self.request("GET", "/api/state")[1]
            self.assertEqual((len(state["records"]), len(state["issues"]), state["reserved"]), (2,1,2))
            self.assertEqual(self.post("resume", {"issue_id":issue,"new_attempt":False})["model_calls"], 0)

    def test_local_http_boundaries_and_text_rendering(self):
        with self.server():
            self.assertEqual(self.request("GET", "/api/state", headers={"Host":"evil.example"})[0], 403)
            self.assertEqual(self.request("GET", "/api/state", headers={"Origin":"https://evil.example"})[0], 403)
            self.assertEqual(self.request("GET", "/api/state", headers={"Sec-Fetch-Site":"cross-site"})[0], 403)
            self.assertEqual(self.request("POST", "/api/ask", {"question":"x"}, {"X-Byte-Token":"bad"})[0], 403)
            self.assertEqual(self.request("POST", "/api/ask", {"question":"x"}, {"Origin":"https://evil.example"})[0], 403)
            for path in ("/.env", "/../operator.json", "/%2e%2e/operator.json", "/unknown", "/api/state?file=.env"):
                self.assertEqual(self.request("GET", path)[0], 404)
            self.assertEqual(self.request("POST", "/api/unknown", {})[0], 404)
            self.assertEqual(self.request("POST", "/api/ask", {}, {"Content-Length":"1048577"})[0], 413)
            self.assertEqual(self.post("ask", {"question":"x", "principal":"other"})["status"], "rejected")
            code, js, headers = self.request("GET", "/app.js")
            self.assertEqual(code, 200)
            for unsafe in ("innerHTML", "insertAdjacentHTML", "document.write", "eval("):
                self.assertNotIn(unsafe, js)
            self.assertIn("textContent", js)
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
            self.assertNotIn("Access-Control-Allow-Origin", headers)
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
            original, issue = self.prepare()
            value = self.post("citation", {"record_id":original["record_id"],"index":0})
            self.assertIn("<img", value["source"]["paragraph"]["text"])

    def test_cancel_read_only_and_no_material_never_construct_gateway(self):
        factory = Mock()
        with self.server(mode="gateway", factory=factory):
            self.request("GET", "/")
            self.request("GET", "/api/state")
            self.assertEqual(self.post("import", {"title":"title","text":"text","confirmed":False})["status"], "cancelled")
            self.assertEqual(self.post("ask", {"question":"no sources"})["model_calls"], 0)
            self.assertEqual(self.request("GET", "/api/state")[1]["reserved"], 0)
        factory.assert_not_called()
        with patch("byte_app.web.WebApp") as construct:
            self.assertEqual(main(["--adapter","gateway"]), 2)
            construct.assert_not_called()

    def test_revoked_history_issue_and_compare_do_not_leak(self):
        with self.server():
            original, issue = self.prepare()
            self.publish(issue)
            new = self.post("resume", {"issue_id":issue,"new_attempt":False})["answer"]
            config = json.loads((self.runtime/"operator.json").read_text(encoding="utf8"))
            with application(self.runtime, config, EvidenceStub()) as (app,auth):
                source = next(s for s in app.qa.sources.list_current(current_read_scopes=["A"], now=now())["sources"] if s["document"]["title"] == "PRIVATE TITLE")
                item = {k:source[k] for k in ("source_key","document","trusted_source")}
                item.update(read_scopes=[], ingested_at=now())
                self.assertEqual(app.qa.sources.publish_batch([item])["status"], "published")
            state = self.request("GET", "/api/state")[1]
            self.assertEqual((state["records"],state["issues"]), ([],[]))
            for action, payload in (("answer", {"record_id":original["record_id"]}), ("answer", {"record_id":new["record_id"]}), ("citation", {"record_id":original["record_id"],"index":0}), ("compare", {"issue_id":issue})):
                result = self.post(action,payload)
                self.assertEqual(result["status"], "unavailable")
                self.assertNotIn("PRIVATE", json.dumps(result))

    def test_failed_attempt_no_auto_retry(self):
        class FailingSecond(EvidenceStub):
            def generate(self, messages):
                if self.calls: raise RuntimeError("synthetic transport failure")
                return super().generate(messages)
        with self.server(factory=FailingSecond):
            original, issue = self.prepare()
            self.publish(issue)
            value = self.post("resume", {"issue_id":issue,"new_attempt":False})
            self.assertEqual((value["status"],value["model_calls"]), ("incomplete",1))
            repeated = self.post("resume", {"issue_id":issue,"new_attempt":False})
            self.assertEqual(repeated["model_calls"], 0)
            self.assertTrue(repeated["needs_new_attempt"])
            self.assertEqual(self.request("GET", "/api/state")[1]["reserved"], 2)

    def test_only_supplement_revoked_issue_survives_repeat_confirm_refresh(self):
        with self.server():
            original, issue = self.prepare()
            self.publish(issue)
            new = self.post("resume", {"issue_id":issue,"new_attempt":False})["answer"]
            comparison = self.post("compare", {"issue_id":issue})
            added = comparison["added_citations"]
            self.assertEqual(len(added), 1)
            citation_index = new["citations"].index(added[0])
            self.assertEqual(self.post("citation", {"record_id":new["record_id"],"index":citation_index})["status"], "available")
            config = json.loads((self.runtime/"operator.json").read_text(encoding="utf8"))
            with application(self.runtime, config, EvidenceStub()) as (app,auth):
                source = app.qa.sources.read_current(added[0]["source_key"], current_read_scopes=["A"], now=now())
                item = {k:source[k] for k in ("document","trusted_source")}
                item.update(source_key=added[0]["source_key"], read_scopes=[], ingested_at=now())
                self.assertEqual(app.qa.sources.publish_batch([item])["status"], "published")
            # The original issue and receipt are still readable: repeat confirm
            # succeeds, then the frontend's normal refresh must remove new data.
            self.assertEqual(self.post("confirm", {"issue_id":issue,"statement":"repeat existing input"})["status"], "already_recorded")
            state = self.request("GET", "/api/state")[1]
            self.assertEqual([r["record_id"] for r in state["records"]], [original["record_id"]])
            self.assertEqual(len(state["issues"]), 1)
            self.assertEqual(state["issues"][0]["issue_id"], issue)
            self.assertEqual(state["issues"][0]["input_status"], "available")
            self.assertEqual(state["issues"][0]["attempt_status"], "unavailable")
            self.assertEqual(state["issues"][0]["publication_status"], "unavailable")
            self.assertEqual(self.post("answer", {"record_id":original["record_id"]})["status"], "available")
            for action, payload in (("answer", {"record_id":new["record_id"]}), ("citation", {"record_id":new["record_id"],"index":citation_index}), ("compare", {"issue_id":issue})):
                value = self.post(action,payload)
                self.assertEqual(value["status"], "unavailable")
                self.assertNotIn("answer", value)
                self.assertNotIn("paragraph", value)
            self.assertEqual(state["reserved"], 2)

    def test_result_association_failure_keeps_attempt_and_replays(self):
        with self.server():
            original, issue = self.prepare()
            self.publish(issue)
            index = Index(self.runtime)
            index.db.execute("CREATE TRIGGER web_test_fail BEFORE UPDATE ON attempts BEGIN SELECT RAISE(ABORT,'synthetic association failure'); END")
            value = self.post("resume", {"issue_id":issue,"new_attempt":False})
            self.assertEqual(value["status"], "incomplete")
            self.assertEqual(index.db.execute("SELECT status FROM attempts").fetchone()[0], "unknown")
            index.db.execute("DROP TRIGGER web_test_fail")
            index.db.close()
            replay = self.post("resume", {"issue_id":issue,"new_attempt":False})
            self.assertEqual((replay["status"],replay["model_calls"]), ("completed",0))
            self.assertEqual(self.request("GET", "/api/state")[1]["reserved"], 2)

    def test_gateway_budget_and_token_survive_workspace_reopen(self):
        factory = Mock(side_effect=EvidenceStub)
        with self.server(mode="gateway",factory=factory):
            old_token = self.token
            self.post("import", {"title":"本人合成","text":"参数未确定","confirmed":True})
            self.assertEqual(self.post("ask", {"question":"q"})["status"], "saved")
        with self.server(mode="gateway",factory=factory):
            self.assertNotEqual(self.token, old_token)
            self.assertEqual(self.request("POST","/api/ask",{"question":"q"},{"X-Byte-Token":old_token})[0],403)
            for _ in range(5): self.assertEqual(self.post("ask", {"question":"q"})["status"], "saved")
            self.assertEqual(self.post("ask", {"question":"seventh"})["status"], "saved")
            db=sqlite3.connect(str(self.runtime/"workbench.sqlite3"))
            try:
                db.executemany("INSERT INTO calls VALUES (?,'gateway','unknown')",[("quota-seed-"+str(i),) for i in range(992)])
                db.commit()
            finally: db.close()
            self.assertEqual(self.post("ask", {"question":"limit"})["status"], "failed")
            self.assertEqual(self.request("GET", "/api/state")[1]["reserved"], 999)
        self.assertEqual(factory.call_count,2)


if __name__ == "__main__": unittest.main()
