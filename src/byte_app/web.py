"""Loopback-only thin UI adapter over personal & multi-role team workbench."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import hashlib
import json
from pathlib import Path
import re
import secrets
from uuid import uuid4

from .workbench import ROOT, Index, LazyAdapter, bootstrap, now, source_item, REQUEST_LIMIT
from .resume_cli import application

STATIC = Path(__file__).with_name("static")


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("nonempty text required")
    return value


def resource_feedback(value, diagnostic=None):
    diagnostic = diagnostic or {}
    reason = value.get("reason")
    if reason in {None, "operation_failed"} and value.get("status") in {"failed", "incomplete"}:
        reason = diagnostic.get("reason") or reason
    reason = reason or value.get("status")
    messages = {
        "workspace_request_limit": (f"当前工作区真实请求预留已达{REQUEST_LIMIT}次上限。", "可继续查看历史、引用、对照和交接桥。"),
        "context_char_limit": ("完整输入超过应用字符阈值，已拦截。", "请发新问题或精简输入；系统不会静默截断历史。"),
        "no_project_material": ("当前项目暂无资料。", "可先在「资料」页导入或一键载入演示数据包。"),
        "invalid_input": ("输入无效或为空。", "检查问题和当前选择；原输入已保留。"),
        "rejected": ("请求参数不符合接口约定。", "请检查输入或刷新页面。"),
        "invalid_gateway_configuration": ("网关配置不可用，尚未发起传输。", "请检查本地 .env 中的网关配置。"),
        "gateway_http_error": ("模型网关返回 HTTP 错误。", "请检查网关服务状态或额度。"),
        "gateway_transport_error": ("网关传输中断，接收结果未知。", "请先查看已保存记录再决定是否重试。"),
        "gateway_output_truncated": ("模型输出被截断，未保存为完整回答。", "请收窄问题范围后重试。"),
        "gateway_invalid_response": ("模型返回结构不符合引用契约。", "请查看诊断详情或重试。"),
        "gateway_request_limit": ("适配器请求上限已达。", "可继续浏览已有记录与引用。"),
    }
    if reason in {"unavailable", "authorization_or_history_unavailable"}:
        reason = "authorization_or_history_unavailable"
        summary, suggestion = "当前角色无此项目/记录访问权限，或关联资料已不可读。", "请核对顶部项目与当前角色范围。"
    elif reason in messages:
        summary, suggestion = messages[reason]
    elif value.get("status") in {"failed", "incomplete", "started"}:
        reason = "result_unknown"
        summary, suggestion = "操作未完成或模型输出未通过契约校验。", "原输入已保留，可检查诊断信息。"
    else:
        summary, suggestion = "操作已完成。", ""
    if diagnostic.get("http_status") in {401, 403}:
        summary = "网关认证或授权拒绝。"
    if diagnostic.get("http_status") == 429:
        summary = "网关限流或额度拒绝。"
    return {
        **value,
        "feedback": {
            "reason": reason, "summary": summary, "suggestion": suggestion,
            "adapter_entries": value.get("model_calls", 0),
            "reservation_created": diagnostic.get("reservation_created", False),
            "outbound": diagnostic.get("outbound", "not_attempted"),
            "provider_received": "unknown" if diagnostic.get("outbound") in {"attempted", "unknown"} else "not_attempted",
        },
    }


class WebApp:
    def __init__(self, runtime, *, mode="stub", factory=None, projects=None, team_session=None, allow_role_switch=False):
        self.runtime, self.mode = Path(runtime), mode
        self.allow_role_switch = bool(allow_role_switch)
        if self.allow_role_switch and team_session is None:
            team_session = "requester"
        if team_session is not None:
            from .team import ACCOUNTS
            if team_session not in ACCOUNTS:
                raise ValueError("unknown trusted team session")
        self.team_session = team_session
        fresh = not (self.runtime / "operator.json").exists()
        if projects is not None and (not projects or any(p not in {"A", "B"} for p in projects)):
            raise ValueError("only authorized local A/B projects")
        bootstrap(self.runtime)
        if fresh and projects is not None:
            config = json.loads((self.runtime / "operator.json").read_text(encoding="utf8"))
            grants = config["principals"][config["operator"]]
            chosen = sorted(set(projects))
            grants["confirmation"].update(read_scopes=chosen + ["common"], confirmation_scopes=chosen)
            grants["publication"].update(projects=chosen, read_scopes=chosen + ["common"], grantable_read_scopes=chosen)
            (self.runtime / "operator.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf8")
        self.index = Index(self.runtime)
        self.adapter = LazyAdapter(self.index, self.runtime, mode, factory)

    def _seed_v03_base(self, app, clock):
        fixture_path = ROOT / "fixtures/knowledge-v0.3/source_documents.json"
        trusted_path = ROOT / "fixtures/knowledge-v0.3/trusted_sources.json"
        docs = json.loads(fixture_path.read_text(encoding="utf8"))["documents"]
        trusted_map = json.loads(trusted_path.read_text(encoding="utf8")).get("sources", {}) if trusted_path.exists() else {}
        # Seed S0 baseline multi-project documents (COMMON + Project A + Project B base docs, excluding later shock updates so user can trigger updates live!)
        s0_ids = {"COMMON", "A-INTRO", "A-MEETING", "A-PLAN", "A-CASE", "A-FLOW", "B-INTRO", "B-CASE"}
        items = []
        for doc in docs:
            if doc["id"] not in s0_ids:
                continue
            body = "\n".join(p["text"] for p in doc["paragraphs"])
            clean_doc = {
                "id": doc["id"], "title": doc["title"], "project": doc["project"], "kind": doc["kind"],
                "published_at": doc["published_at"], "effective_from": doc["effective_from"],
                "logical_source_id": doc["logical_source_id"], "paragraphs": doc["paragraphs"],
                "content_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            }
            t_meta = trusted_map.get(doc["id"], {})
            scopes = ["A", "B", "common"] if doc["project"] == "common" else [doc["project"]]
            items.append({
                "source_key": {"namespace": "v03-fixture", "upstream_source_id": doc["id"]},
                "document": clean_doc,
                "read_scopes": scopes,
                "ingested_at": clock,
                "trusted_source": {
                    "issuer_authenticated": True,
                    "publication_class": t_meta.get("publication_class", "official_project_doc"),
                    "publisher_id": t_meta.get("publisher_id", "project-office"),
                    "authorized_scope": [doc["project"]],
                    "provenance": "seeded v0.3 baseline multi-project fixture",
                    "confirmation_status": "official_baseline",
                },
            })
        result = app.qa.sources.publish_batch(items)
        return {"status": result["status"], "seeded_count": len(items), "model_calls": 0}

    def handle(self, action, data):
        self.adapter.last_diagnostic = None
        if action == "switch_role":
            if not self.allow_role_switch:
                return resource_feedback({"status": "unavailable", "model_calls": 0})
            from .team import ACCOUNTS
            if not isinstance(data, dict) or set(data) != {"role"} or data["role"] not in ACCOUNTS:
                return resource_feedback({"status": "rejected", "model_calls": 0})
            self.team_session = data["role"]
            return self.handle("state", {})

        config = json.loads((self.runtime / "operator.json").read_text(encoding="utf8"))
        policies = None
        if self.team_session is not None:
            from .team import session_config
            config, policies = session_config(config, self.team_session)
        with application(self.runtime, config, self.adapter, self.mode == "gateway") as (app, auth):
            # Keep the frozen context's close path normal on local UI failures.
            try:
                if action == "seed_demo":
                    if not self.allow_role_switch or not isinstance(data, dict) or set(data) != set():
                        value = {"status": "unavailable", "model_calls": 0}
                    else:
                        value = self._seed_v03_base(app, now())
                elif action.startswith("handover_"):
                    if policies is None:
                        value = {"status": "unavailable", "model_calls": 0}
                    else:
                        from .handover import HandoverBridge
                        value = HandoverBridge(app, policies).handle(action, data, auth, now())
                        if action == "handover_adopt" and value.get("record_id"):
                            self.index.db.execute("INSERT OR IGNORE INTO records VALUES (?)", (value["record_id"],))
                elif action.startswith("follow_") or action.startswith("knock_") or action == "contribute":
                    if policies is None:
                        value = {"status": "unavailable", "model_calls": 0}
                    else:
                        from .subscriptions import Subscriptions
                        value = Subscriptions(app, policies).handle(action, data, auth, now())
                        if action == "follow_ask" and value.get("status") == "saved":
                            self.index.db.execute("INSERT OR IGNORE INTO records VALUES (?)", (value["record_id"],))
                        if action == "follow_reanswer" and (value.get("answer") or {}).get("record_id"):
                            self.index.db.execute("INSERT OR IGNORE INTO records VALUES (?)", (value["answer"]["record_id"],))
                elif policies is not None and action == "ask" and isinstance(data, dict) and set(data) <= {"question", "project", "continue_record_id"} and "question" in data:
                    from .subscriptions import Subscriptions
                    payload = {"question": data["question"], "project": data.get("project", "A")}
                    if "continue_record_id" in data:
                        payload["continue_record_id"] = data["continue_record_id"]
                    value = Subscriptions(app, policies).handle("follow_ask", payload, auth, now())
                    if value.get("status") == "saved":
                        self.index.db.execute("INSERT OR IGNORE INTO records VALUES (?)", (value["record_id"],))
                elif policies is not None and action == "import" and isinstance(data, dict) and set(data) in [{"title", "text", "confirmed"}, {"title", "text", "confirmed", "project"}, {"title", "text", "confirmed", "project", "effective_from"}]:
                    from .subscriptions import Subscriptions
                    extra = {"effective_from": data["effective_from"]} if "effective_from" in data else {}
                    value = Subscriptions(app, policies).handle("contribute", {"publication_id": uuid4().hex, "title": data["title"], "text": data["text"], "confirmed": data["confirmed"], "project": data.get("project", "A"), **extra}, auth, now())
                elif action.startswith("verify_"):
                    if policies is None:
                        value = {"status": "unavailable", "model_calls": 0}
                    else:
                        from .team import TeamVerification
                        value = TeamVerification(app, policies).handle(action, data, auth, now())
                        if action == "verify_ask" and value.get("status") == "saved":
                            self.index.db.execute("INSERT OR IGNORE INTO records VALUES (?)", (value["record_id"],))
                        if action == "verify_resume" and (value.get("answer") or {}).get("record_id"):
                            self.index.db.execute("INSERT OR IGNORE INTO records VALUES (?)", (value["answer"]["record_id"],))
                        if action == "verify_decide" and value.get("receipt") and value["status"] == "decision_published":
                            from .subscriptions import Subscriptions
                            checked = Subscriptions(app, policies).process(value["receipt"]["source_key"], app.identity(auth, now()), now())
                            value["model_calls"] = checked["model_calls"]
                else:
                    value = self.dispatch(app, auth, action, data)
            except ValueError:
                value = {"status": "rejected", "reason": "invalid_input", "model_calls": 0}
            except Exception:
                value = {"status": "incomplete", "message": "操作未完成；授权、输入、模型或保存故障。不会自动重试。", "model_calls": "unknown"}
            if policies is not None and self.allow_role_switch and action in {"state", "follow_list"} and value.get("status") == "available":
                value["role_badges"] = self._demo_role_badges(app, policies)
            if action == "state" and policies is not None:
                from .team import ACCOUNTS
                role_info = policies[auth["principal_id"]]
                available_roles = [
                    {"session": k, "role": v["role"], "label": v["label"], "projects": policies[v["principal"]]["projects"]}
                    for k, v in ACCOUNTS.items()
                    if policies.get(v["principal"], {}).get("active")
                ] if self.allow_role_switch else []
                value = {
                    **value,
                    "team_session": self.team_session,
                    "team_role": role_info["role"],
                    "team_label": ACCOUNTS[self.team_session]["label"],
                    "allow_role_switch": self.allow_role_switch,
                    "available_roles": available_roles,
                }
            return resource_feedback(value, self.adapter.last_diagnostic) if action != "state" else value

    @staticmethod
    def _demo_role_badges(app, policies):
        from .subscriptions import Subscriptions
        from .team import ACCOUNTS, TeamVerification
        ts = now()
        subs = Subscriptions(app, policies)
        tv = TeamVerification(app, policies)
        badges = {}
        for session_key, meta in ACCOUNTS.items():
            principal = meta["principal"]
            if not policies.get(principal, {}).get("active"):
                continue
            if meta["role"] in {"requester", "handover"}:
                res = subs.listing(principal, ts).get("results", [])
                badges[session_key] = sum(1 for r in res if r.get("unread"))
            elif meta["role"] == "contributor":
                badges[session_key] = subs.knock_list({}, {"principal_id": principal, "authenticated": True}, ts).get("inbox_count", 0)
            elif meta["role"] == "verifier":
                k_cnt = subs.knock_list({}, {"principal_id": principal, "authenticated": True}, ts).get("inbox_count", 0)
                t_cnt = sum(1 for t in tv.tasks({"principal_id": principal, "authenticated": True}, ts).get("tasks", []) if t.get("state") == "pending_verification")
                badges[session_key] = k_cnt + t_cnt
        return badges

    def dispatch(self, app, auth, action, data):
        fields = {
            "state": set(), "sources": {"project"}, "import": {"title", "text", "confirmed"}, "ask": {"question"},
            "answer": {"record_id"}, "citation": {"record_id", "index"}, "source_paragraph": {"source_key", "version_id", "paragraph_id"},
            "create": {"record_id", "gap"}, "confirm": {"issue_id", "statement"},
            "publish": {"issue_id", "title", "text", "confirmed"},
            "resume": {"issue_id", "new_attempt"}, "compare": {"issue_id"}, "estimate": {"question"},
        }
        combinations = [fields[action]] if action in fields else []
        if action == "import":
            combinations.append(fields[action] | {"project"})
        if action in {"ask", "estimate"}:
            combinations += [fields[action] | {"project"}, fields[action] | {"project", "continue_record_id"}]
        if action in {"ask", "estimate"}:
            combinations += [combo | {"answer_mode"} for combo in list(combinations)]
        if not isinstance(data, dict) or set(data) not in combinations:
            return {"status": "rejected", "message": "未知操作或输入字段。"}
        if "answer_mode" in data and data["answer_mode"] != "linked":
            return {"status": "rejected", "reason": "invalid_input", "model_calls": 0}
        identity = app.identity(auth, now())
        if identity is None:
            return {"status": "unavailable", "records": [], "issues": [], "message": "当前授权不可用。"}
        projects = [p for p in ("A", "B") if p in identity["current_read_scopes"]]
        if action in {"import", "ask", "estimate", "sources"} and data.get("project", "A") not in projects and data.get("project") != "common":
            return {"status": "unavailable", "model_calls": 0}
        if action == "sources":
            target = data["project"]
            if target not in projects:
                return {"status": "unavailable", "model_calls": 0}
            raw_sources = app.qa.sources.list_current(current_read_scopes=identity["current_read_scopes"], now=now()).get("sources", [])
            docs = [
                {
                    "source_key": s["source_key"], "version_id": s["version_id"],
                    "title": s["document"]["title"], "project": s["document"]["project"],
                    "kind": s["document"]["kind"], "published_at": s["document"]["published_at"],
                    "effective_from": s["document"]["effective_from"],
                    "publication_class": s["trusted_source"]["publication_class"],
                    "publisher_id": s["trusted_source"]["publisher_id"],
                    "paragraphs": s["document"]["paragraphs"],
                }
                for s in raw_sources if s["document"]["project"] in {target, "common"}
            ]
            return {"status": "available", "sources": docs, "model_calls": 0}
        if action == "source_paragraph":
            para = app.qa.sources.read_paragraph(data["source_key"], text(data["version_id"]), text(data["paragraph_id"]), current_read_scopes=identity["current_read_scopes"], now=now())
            if para["status"] != "available":
                return {"status": "unavailable", "model_calls": 0}
            current = app.qa.sources.read_current(data["source_key"], current_read_scopes=identity["current_read_scopes"], now=now())
            if current["status"] != "available":
                return {"status": "unavailable", "model_calls": 0}
            return {"status": "available", "reference": {"source_key": data["source_key"], "version_id": data["version_id"], "paragraph_id": data["paragraph_id"]}, "source": para, "current_title": current["document"]["title"], "current_identity": current["trusted_source"], "model_calls": 0}
        if action == "state":
            records, issues = [], []
            for row in self.index.db.execute("SELECT id FROM records ORDER BY rowid DESC"):
                value = app.qa.read_history(row[0], **identity)
                if value["status"] == "available":
                    records.append({"record_id": row[0], "question": value["question"], "project": value["project"], "created_at": value.get("created_at")})
            for row in self.index.db.execute("SELECT * FROM issues ORDER BY rowid"):
                value = app.status(row["id"], auth=auth, now=now())
                if value["status"] == "pending":
                    original = app.qa.read_history(row["record_id"], **identity)
                    if original["status"] != "available":
                        continue
                    event = app.intake.read_event(row["event_id"], auth_context=auth, now=now()) if row["event_id"] else {"status": "not_recorded"}
                    publication = app.publication.read_command(row["command_id"], auth_context=auth, now=now()) if row["command_id"] else {"status": "not_published"}
                    attempt = app.read_attempt(row["attempt_id"], auth=auth, now=now()) if row["attempt_id"] else {"status": "not_started"}
                    issues.append({
                        "issue_id": row["id"], "question": value["issue"]["question"], "gap": value["issue"]["gap"], "state": "pending", "project": original["project"],
                        "input_status": event["status"], "publication_status": publication["status"], "attempt_status": attempt["status"],
                    })
            used = self.index.count(self.mode)
            all_sources = app.qa.sources.list_current(current_read_scopes=identity["current_read_scopes"], now=now()).get("sources", [])
            return {
                "status": "available", "workspace": self.runtime.name, "mode": self.mode, "reserved": used, "projects": projects,
                "sources_count": len(all_sources),
                "budget": {"limit": REQUEST_LIMIT, "reserved": self.index.count("gateway"), "remaining": max(0, REQUEST_LIMIT - self.index.count("gateway")), "scope": "same_workspace_web_terminal_and_restarts"},
                "remaining": max(0, REQUEST_LIMIT - used) if self.mode == "gateway" else None, "records": records, "issues": issues,
            }
        if action == "import":
            if data["confirmed"] is not True:
                return {"status": "cancelled", "model_calls": 0}
            item = source_item(text(data["title"]), text(data["text"]), auth["principal_id"], now(), project=data.get("project", "A"))
            return app.qa.sources.publish_batch([item])
        if action in {"ask", "estimate"}:
            project = data.get("project", "A")
            session = uuid4().hex if "project" in data else self.index.db.execute("SELECT id FROM session").fetchone()[0]
            conversation = {}
            if "answer_mode" in data:
                conversation["answer_mode"] = "linked"
            if "continue_record_id" in data:
                identifier = text(data["continue_record_id"])
                prior = app.qa.history.read_record(identifier, **identity)
                visible = app.qa.read_history(identifier, **identity)
                if prior["status"] != "available" or visible["status"] != "available" or visible["project"] != project:
                    return {"status": "unavailable", "model_calls": 0}
                session = prior["record"]["session_id"]
                conversation["conversation_record_ids"] = visible.get("conversation_record_ids", []) + [identifier]
                if visible.get("answer_mode") == "linked":
                    conversation["answer_mode"] = "linked"
            if action == "estimate":
                return app.qa.estimate(text(data["question"]), project, session, **conversation, **identity)
            if self.mode == "gateway" and self.index.count("gateway") >= REQUEST_LIMIT:
                return {"status": "failed", "reason": "workspace_request_limit", "model_calls": 0}
            value = app.qa.ask(text(data["question"]), project, session, **conversation, **identity, diagnostics=True)
            if value["status"] == "saved":
                self.index.db.execute("INSERT OR IGNORE INTO records VALUES (?)", (value["record_id"],))
            return value
        if action == "answer":
            return app.qa.read_history(text(data["record_id"]), **identity)
        if action == "citation":
            value = app.qa.open_citation(text(data["record_id"]), data["index"], **identity)
            if value["status"] != "available":
                return {"status": "unavailable"}
            current = app.qa.sources.read_current(value["reference"]["source_key"], current_read_scopes=identity["current_read_scopes"], now=now())
            if current["status"] != "available":
                return {"status": "unavailable"}
            return {**value, "current_title": current["document"]["title"], "current_identity": current["trusted_source"]}
        if action == "create":
            identifier = uuid4().hex
            original = app.qa.read_history(text(data["record_id"]), **identity)
            if original["status"] != "available" or original["project"] not in projects:
                return {"status": "unavailable", "model_calls": 0}
            value = app.create(data["record_id"], identifier, text(data["gap"]), [original["project"]], auth=auth, now=now())
            if value["status"] == "pending":
                self.index.db.execute("INSERT INTO issues(id,record_id) VALUES (?,?)", (identifier, data["record_id"]))
            return value
        issue = self.index.db.execute("SELECT * FROM issues WHERE id=?", (text(data["issue_id"]),)).fetchone()
        if issue is None or app.status(issue["id"], auth=auth, now=now())["status"] != "pending":
            return {"status": "unavailable"}
        if action == "confirm":
            if issue["event_id"]:
                value = app.intake.read_event(issue["event_id"], auth_context=auth, now=now())
                return {"status": "already_recorded" if value["status"] == "available" else "unavailable"}
            identifier, clock = uuid4().hex, now()
            value = app.confirm({"event_id": identifier, "issue_id": issue["id"], "statement": text(data["statement"]), "occurred_at": clock}, auth=auth, now=clock)
            if value["status"] in {"input_recorded", "unchanged"}:
                self.index.db.execute("UPDATE issues SET event_id=? WHERE id=?", (identifier, issue["id"]))
            return value
        if action == "publish":
            if data["confirmed"] is not True:
                return {"status": "cancelled", "model_calls": 0}
            if not issue["event_id"]:
                return {"status": "not_ready", "model_calls": 0}
            if issue["command_id"]:
                return app.publication.read_command(issue["command_id"], auth_context=auth, now=now())
            identifier, clock = uuid4().hex, now()
            original = app.qa.read_history(issue["record_id"], **identity)
            if original["status"] != "available" or original["project"] not in projects:
                return {"status": "unavailable", "model_calls": 0}
            command = {
                "command_id": identifier, "event_id": issue["event_id"], "created_at": clock,
                "source_item": source_item(text(data["title"]), text(data["text"]), auth["principal_id"], clock, project=original["project"]),
            }
            self.index.db.execute("UPDATE issues SET command_id=? WHERE id=?", (identifier, issue["id"]))
            (self.runtime / "traces" / (identifier + "-publication.json")).write_text(json.dumps(command, ensure_ascii=False), encoding="utf8")
            return app.publish(issue["id"], command, auth=auth, now=clock)
        if action == "compare":
            if not issue["attempt_id"]:
                return {"status": "not_ready"}
            value = app.read_attempt(issue["attempt_id"], auth=auth, now=now())
            if value["status"] != "completed":
                return {"status": value["status"]}
            old = app.qa.read_history(value["original_record_id"], **identity)
            new = app.qa.read_history(value["answer"]["record_id"], **identity)
            if old["status"] != "available" or new["status"] != "available":
                return {"status": "unavailable"}
            added = [r for r in new["citations"] if r not in old["citations"]]
            return {"status": "available", "old": old, "new": new, "added_citations": added, "meaning": "saved_not_adopted_or_resolved"}
        if action == "resume":
            if type(data["new_attempt"]) is not bool:
                return {"status": "rejected"}
            if not issue["event_id"] or not issue["command_id"]:
                return {"status": "not_ready", "model_calls": 0}
            attempt = issue["attempt_id"]
            if attempt and not data["new_attempt"]:
                existing = app.read_attempt(attempt, auth=auth, now=now())
                if existing["status"] != "completed":
                    return {"status": existing["status"], "needs_new_attempt": True, "model_calls": 0}
            if not attempt or data["new_attempt"]:
                if self.mode == "gateway" and self.index.count("gateway") >= REQUEST_LIMIT:
                    return {"status": "failed", "reason": "workspace_request_limit", "model_calls": 0}
                attempt = uuid4().hex
                self.index.db.execute("INSERT INTO attempts(id,issue_id,status) VALUES (?,?,'unknown')", (attempt, issue["id"]))
                self.index.db.execute("UPDATE issues SET attempt_id=? WHERE id=?", (attempt, issue["id"]))
            value = app.resume(issue["id"], issue["event_id"], issue["command_id"], attempt, auth=auth, now=now())
            rid = value.get("answer", {}).get("record_id")
            self.index.db.execute("UPDATE attempts SET status=?,new_record_id=? WHERE id=?", (value["status"], rid, attempt))
            if rid:
                self.index.db.execute("INSERT OR IGNORE INTO records VALUES (?)", (rid,))
            return value


ALLOWED_ACTIONS = {
    "import", "ask", "estimate", "answer", "citation", "sources", "source_paragraph",
    "create", "confirm", "publish", "resume", "compare",
    "verify_ask", "verify_start", "verify_tasks", "verify_decide", "verify_resume",
    "follow_ask", "follow_estimate", "follow_read", "follow_reanswer", "follow_set", "follow_cancel", "follow_list", "contribute",
    "knock_create", "knock_list", "knock_reply", "knock_forward",
    "handover_view", "handover_adopt",
    "switch_role", "seed_demo",
}


class LocalServer(HTTPServer):
    def __init__(self, address, app):
        if address[0] != "127.0.0.1":
            raise ValueError("loopback only")
        super().__init__(address, Handler)
        self.app, self.token = app, secrets.token_urlsafe(32)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, value, mime="application/json; charset=utf-8"):
        payload = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; font-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def _drain_small_body(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if 0 < length <= 65536 and not self.headers.get("Transfer-Encoding"):
                self.rfile.read(length)
        except Exception:
            pass

    def local(self, *, write=False):
        host = f"127.0.0.1:{self.server.server_port}"
        origin = self.headers.get("Origin")
        if (self.headers.get("Host") != host or self.headers.get("Sec-Fetch-Site") == "cross-site"
                or (origin is not None and origin != "http://" + host)
                or (write and (origin != "http://" + host or self.headers.get("X-Byte-Token") != self.server.token))):
            self._drain_small_body()
            self.reply(403, {"status": "rejected", "message": "仅允许本机同源操作。"})
            return False
        return True

    def do_GET(self):
        if not self.local():
            return
        if self.path == "/api/state":
            try:
                value = self.server.app.handle("state", {})
            except Exception:
                value = {"status": "incomplete", "records": [], "issues": []}
            self.reply(200, {**value, "token": self.server.token})
        elif self.path in {"/", "/app.js", "/team.js", "/style.css"}:
            name, mime = {
                "/": ("index.html", "text/html; charset=utf-8"),
                "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                "/team.js": ("team.js", "text/javascript; charset=utf-8"),
                "/style.css": ("style.css", "text/css; charset=utf-8"),
            }[self.path]
            self.reply(200, (STATIC / name).read_bytes(), mime)
        else:
            self.reply(404, {"status": "not_found"})

    def do_POST(self):
        if not self.local(write=True):
            return
        action = self.path.removeprefix("/api/")
        if self.path != "/api/" + action or action not in ALLOWED_ACTIONS:
            self._drain_small_body()
            self.reply(404, {"status": "not_found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "-1"))
            if not 0 <= length <= 1_048_576 or self.headers.get("Transfer-Encoding"):
                self.reply(413, {"status": "rejected"})
                return
            if self.headers.get_content_type() != "application/json":
                self.reply(415, {"status": "rejected"})
                return
            value = json.loads(self.rfile.read(length).decode("utf8"))
        except Exception:
            self.reply(400, {"status": "rejected", "message": "无效输入。"})
            return
        try:
            result = self.server.app.handle(action, value)
        except Exception:
            result = {"status": "incomplete", "message": "操作未完成，不会自动重试。", "model_calls": "unknown"}
        self.reply(200, result)


def main(argv=None):
    parser = argparse.ArgumentParser(description="byte 多项目团队知识问答与风险熔断工作台")
    parser.add_argument("--workspace", default="default")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--adapter", choices=("stub", "gateway"), default="stub")
    parser.add_argument("--allow-real", action="store_true")
    parser.add_argument("--projects", nargs="+", choices=("A", "B"), help="仅首次新工作区建立本人合成项目授权")
    parser.add_argument("--team-session", choices=("requester", "contributor", "verifier_a", "verifier_b", "handover"), help="固定单个本地角色会话")
    parser.add_argument("--demo", action="store_true", help="启用单端口多角色视角切换演示工作台")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[\w-]{1,64}", args.workspace):
        parser.error("无效工作区名称")
    if args.adapter == "gateway" and not args.allow_real:
        print("真实模式需要 --allow-real，未读取 .env，零调用。")
        return 2
    app = WebApp(
        ROOT / ".coordination/runtime/workbench" / args.workspace,
        mode=args.adapter,
        projects=args.projects,
        team_session=args.team_session,
        allow_role_switch=args.demo or (args.team_session is None and args.projects is not None),
    )
    server = LocalServer(("127.0.0.1", args.port), app)
    print(f"本地页面：http://127.0.0.1:{server.server_port} ｜工作区 {args.workspace} ｜模式 {args.adapter}。Ctrl+C 停止。", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.index.db.close()
    return 0
