"""Loopback-only thin UI adapter over the frozen personal workbench."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re
import secrets
from uuid import uuid4

from .workbench import ROOT, Index, LazyAdapter, bootstrap, now, source_item
from .resume_cli import application

STATIC = Path(__file__).with_name("static")


def text(value):
    if not isinstance(value, str) or not value.strip(): raise ValueError("nonempty text required")
    return value


class WebApp:
    def __init__(self, runtime, *, mode="stub", factory=None):
        self.runtime, self.mode = Path(runtime), mode
        bootstrap(self.runtime)
        self.index = Index(self.runtime)
        self.adapter = LazyAdapter(self.index, self.runtime, mode, factory)

    def handle(self, action, data):
        config = json.loads((self.runtime / "operator.json").read_text(encoding="utf8"))
        with application(self.runtime, config, self.adapter, self.mode == "gateway") as (app, auth):
            # Keep the frozen context's close path normal on local UI failures.
            try: return self.dispatch(app, auth, action, data)
            except Exception: return {"status": "incomplete", "message": "操作未完成；授权、输入、模型或保存故障。不会自动重试。", "model_calls": "unknown"}

    def dispatch(self, app, auth, action, data):
        fields = {"state": set(), "import": {"title", "text", "confirmed"}, "ask": {"question"},
                  "answer": {"record_id"}, "citation": {"record_id", "index"}, "create": {"record_id", "gap"},
                  "confirm": {"issue_id", "statement"}, "publish": {"issue_id", "title", "text", "confirmed"},
                  "resume": {"issue_id", "new_attempt"}, "compare": {"issue_id"}}
        if action not in fields or not isinstance(data, dict) or set(data) != fields[action]:
            return {"status": "rejected", "message": "未知操作或输入字段。"}
        identity = app.identity(auth, now())
        if identity is None:
            return {"status": "unavailable", "records": [], "issues": [], "message": "本人当前授权不可用。"}
        if action == "state":
            records, issues = [], []
            for row in self.index.db.execute("SELECT id FROM records ORDER BY rowid"):
                value = app.qa.read_history(row[0], **identity)
                if value["status"] == "available": records.append({"record_id": row[0], "question": value["question"]})
            for row in self.index.db.execute("SELECT * FROM issues ORDER BY rowid"):
                value = app.status(row["id"], auth=auth, now=now())
                if value["status"] == "pending":
                    event = app.intake.read_event(row["event_id"], auth_context=auth, now=now()) if row["event_id"] else {"status": "not_recorded"}
                    publication = app.publication.read_command(row["command_id"], auth_context=auth, now=now()) if row["command_id"] else {"status": "not_published"}
                    attempt = app.read_attempt(row["attempt_id"], auth=auth, now=now()) if row["attempt_id"] else {"status": "not_started"}
                    issues.append({"issue_id": row["id"], "question": value["issue"]["question"], "gap": value["issue"]["gap"], "state": "pending",
                                   "input_status": event["status"], "publication_status": publication["status"], "attempt_status": attempt["status"]})
            used = self.index.count(self.mode)
            return {"status": "available", "workspace": self.runtime.name, "mode": self.mode, "reserved": used,
                    "remaining": max(0, 6-used) if self.mode == "gateway" else None, "records": records, "issues": issues}
        if action == "import":
            if data["confirmed"] is not True: return {"status": "cancelled", "model_calls": 0}
            item = source_item(text(data["title"]), text(data["text"]), auth["principal_id"], now())
            return app.qa.sources.publish_batch([item])
        if action == "ask":
            value = app.qa.ask(text(data["question"]), "A", self.index.db.execute("SELECT id FROM session").fetchone()[0], **identity)
            if value["status"] == "saved": self.index.db.execute("INSERT OR IGNORE INTO records VALUES (?)", (value["record_id"],))
            return value
        if action == "answer": return app.qa.read_history(text(data["record_id"]), **identity)
        if action == "citation":
            value = app.qa.open_citation(text(data["record_id"]), data["index"], **identity)
            if value["status"] != "available": return {"status": "unavailable"}
            current = app.qa.sources.read_current(value["reference"]["source_key"], current_read_scopes=identity["current_read_scopes"], now=now())
            if current["status"] != "available": return {"status": "unavailable"}
            return {**value, "current_title": current["document"]["title"], "current_identity": current["trusted_source"]}
        if action == "create":
            identifier = uuid4().hex
            value = app.create(text(data["record_id"]), identifier, text(data["gap"]), ["A"], auth=auth, now=now())
            if value["status"] == "pending": self.index.db.execute("INSERT INTO issues(id,record_id) VALUES (?,?)", (identifier, data["record_id"]))
            return value
        issue = self.index.db.execute("SELECT * FROM issues WHERE id=?", (text(data["issue_id"]),)).fetchone()
        if issue is None or app.status(issue["id"], auth=auth, now=now())["status"] != "pending": return {"status": "unavailable"}
        if action == "confirm":
            if issue["event_id"]:
                value = app.intake.read_event(issue["event_id"], auth_context=auth, now=now())
                return {"status": "already_recorded" if value["status"] == "available" else "unavailable"}
            identifier, clock = uuid4().hex, now()
            value = app.confirm({"event_id": identifier, "issue_id": issue["id"], "statement": text(data["statement"]), "occurred_at": clock}, auth=auth, now=clock)
            if value["status"] in {"input_recorded", "unchanged"}: self.index.db.execute("UPDATE issues SET event_id=? WHERE id=?", (identifier, issue["id"]))
            return value
        if action == "publish":
            if data["confirmed"] is not True: return {"status": "cancelled", "model_calls": 0}
            if not issue["event_id"]: return {"status": "not_ready", "model_calls": 0}
            if issue["command_id"]: return app.publication.read_command(issue["command_id"], auth_context=auth, now=now())
            identifier, clock = uuid4().hex, now()
            command = {"command_id": identifier, "event_id": issue["event_id"], "created_at": clock,
                       "source_item": source_item(text(data["title"]), text(data["text"]), auth["principal_id"], clock)}
            self.index.db.execute("UPDATE issues SET command_id=? WHERE id=?", (identifier, issue["id"]))
            (self.runtime / "traces" / (identifier + "-publication.json")).write_text(json.dumps(command, ensure_ascii=False), encoding="utf8")
            return app.publish(issue["id"], command, auth=auth, now=clock)
        if action == "compare":
            if not issue["attempt_id"]: return {"status": "not_ready"}
            value = app.read_attempt(issue["attempt_id"], auth=auth, now=now())
            if value["status"] != "completed": return {"status": value["status"]}
            old = app.qa.read_history(value["original_record_id"], **identity)
            new = app.qa.read_history(value["answer"]["record_id"], **identity)
            if old["status"] != "available" or new["status"] != "available": return {"status": "unavailable"}
            added = [r for r in new["citations"] if r not in old["citations"]]
            return {"status": "available", "old": old, "new": new, "added_citations": added, "meaning": "saved_not_adopted_or_resolved"}
        if action == "resume":
            if type(data["new_attempt"]) is not bool: return {"status": "rejected"}
            if not issue["event_id"] or not issue["command_id"]: return {"status": "not_ready", "model_calls": 0}
            attempt = issue["attempt_id"]
            if attempt and not data["new_attempt"]:
                existing = app.read_attempt(attempt, auth=auth, now=now())
                if existing["status"] != "completed": return {"status": existing["status"], "needs_new_attempt": True, "model_calls": 0}
            if not attempt or data["new_attempt"]:
                attempt = uuid4().hex
                self.index.db.execute("INSERT INTO attempts(id,issue_id,status) VALUES (?,?,'unknown')", (attempt, issue["id"]))
                self.index.db.execute("UPDATE issues SET attempt_id=? WHERE id=?", (attempt, issue["id"]))
            value = app.resume(issue["id"], issue["event_id"], issue["command_id"], attempt, auth=auth, now=now())
            rid = value.get("answer", {}).get("record_id")
            self.index.db.execute("UPDATE attempts SET status=?,new_record_id=? WHERE id=?", (value["status"], rid, attempt))
            if rid: self.index.db.execute("INSERT OR IGNORE INTO records VALUES (?)", (rid,))
            return value


class LocalServer(HTTPServer):
    def __init__(self, address, app):
        if address[0] != "127.0.0.1": raise ValueError("loopback only")
        super().__init__(address, Handler)
        self.app, self.token = app, secrets.token_urlsafe(32)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass

    def reply(self, code, value, mime="application/json; charset=utf-8"):
        payload = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def local(self, *, write=False):
        host = f"127.0.0.1:{self.server.server_port}"
        origin = self.headers.get("Origin")
        if (self.headers.get("Host") != host or self.headers.get("Sec-Fetch-Site") == "cross-site"
                or (origin is not None and origin != "http://" + host)
                or (write and (origin != "http://" + host or self.headers.get("X-Byte-Token") != self.server.token))):
            self.reply(403, {"status": "rejected", "message": "仅允许本机同源操作。"})
            return False
        return True

    def do_GET(self):
        if not self.local(): return
        if self.path == "/api/state":
            try: value = self.server.app.handle("state", {})
            except Exception: value = {"status": "incomplete", "records": [], "issues": []}
            self.reply(200, {**value, "token": self.server.token})
        elif self.path in {"/", "/app.js", "/style.css"}:
            name, mime = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8")}[self.path]
            self.reply(200, (STATIC / name).read_bytes(), mime)
        else: self.reply(404, {"status": "not_found"})

    def do_POST(self):
        if not self.local(write=True): return
        action = self.path.removeprefix("/api/")
        if self.path != "/api/" + action or action not in {"import", "ask", "answer", "citation", "create", "confirm", "publish", "resume", "compare"}:
            self.reply(404, {"status": "not_found"}); return
        try:
            length = int(self.headers.get("Content-Length", "-1"))
            if not 0 <= length <= 1_048_576 or self.headers.get("Transfer-Encoding"):
                self.reply(413, {"status": "rejected"}); return
            if self.headers.get_content_type() != "application/json":
                self.reply(415, {"status": "rejected"}); return
            value = json.loads(self.rfile.read(length).decode("utf8"))
        except Exception:
            self.reply(400, {"status": "rejected", "message": "无效输入。"}); return
        try: result = self.server.app.handle(action, value)
        except Exception: result = {"status": "incomplete", "message": "操作未完成，不会自动重试。", "model_calls": "unknown"}
        self.reply(200, result)


def main(argv=None):
    parser = argparse.ArgumentParser(description="byte 最小本地网页，仅本人合成资料")
    parser.add_argument("--workspace", default="default")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--adapter", choices=("stub", "gateway"), default="stub")
    parser.add_argument("--allow-real", action="store_true")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[\w-]{1,64}", args.workspace): parser.error("无效工作区名称")
    if args.adapter == "gateway" and not args.allow_real:
        print("真实模式需要 --allow-real，未读取 .env，零调用。")
        return 2
    app = WebApp(ROOT / ".coordination/runtime/workbench" / args.workspace, mode=args.adapter)
    server = LocalServer(("127.0.0.1", args.port), app)
    print(f"本地页面：http://127.0.0.1:{server.server_port} ｜工作区 {args.workspace} ｜模式 {args.adapter}；仅合成资料，非生产认证。Ctrl+C 停止。", flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close(); app.index.db.close()
    return 0
