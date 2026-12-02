"""Thin personal synthetic confirmation-to-new-answer integration."""
from copy import deepcopy
import json

from byte_core.sources import encoded, instant
from byte_eval.runner import Response
from .qa import OfflineQAStub


class EvidenceStub(OfflineQAStub):
    """Only copies current evidence pointers; never supplies a business answer."""
    def generate(self, messages):
        self._calls.append(deepcopy(messages))
        system = messages[0]["content"]
        payload = json.loads(messages[1]["content"])
        if '"matched_knock_id"' in system and '"blocks"' not in system:
            open_list = payload.get("open_knocks") or []
            return Response(encoded({"matched_knock_id": open_list[0]["knock_id"] if open_list else ""}))
        if '"matches"' in system:
            text = "\n".join(p["text"] for p in payload["new_source"]["document"]["paragraphs"])
            breaking = any(w in text for w in ("暂停", "停收", "作废", "周四"))
            matches = [
                {
                    "subscription_id": c["subscription_id"],
                    "kind": "changed" if breaking else ("filled" if c["focus"].get("gap") else "changed"),
                    "severity": "breaking" if breaking else ("supplement" if c["focus"].get("gap") else "adjustment"),
                    "before_after": f"【离线模拟】新入库资料《{payload['new_source']['document']['title']}》触发{'高危颠覆熔断' if breaking else '关联更新'}",
                    "reason": "离线契约模拟匹配结果",
                    "citation_indices": [1],
                }
                for c in payload["candidates"]
            ]
            return Response(encoded({"matches": matches}))
        documents = payload["documents"]
        refs = [{"source_key": d["source_key"], "version_id": d["version_id"], "paragraph_id": p["id"]} for d in documents for p in d["document"]["paragraphs"]]
        question = messages[-1]["content"]
        if "follow_candidate" in system:
            has_gap = any(w in question for w in ("邮箱", "缺口", "待定", "批次")) and "follow_target" not in payload
            first_snippet = documents[0]["document"]["paragraphs"][0]["text"][:28]
            blocks = [{"kind": "conclusion", "text": "【离线模拟】已关联当前项目授权证据段落，点击右上角标即可在右侧浮层核对原文。", "citation_indices": list(range(1, min(3, len(refs)) + 1)), "quotes": {"1": first_snippet}}]
            clean_q = question.strip().rstrip("？?。.")
            if has_gap:
                blocks.append({"kind": "gap", "text": f"【离线模拟缺口】当前资料尚未记载「{clean_q}」的具体执行参数。", "citation_indices": [], "quotes": {}})
            follow = {"scope": "retail-applications", "terms": [payload.get("project", "A")], "gap": f"尚缺「{clean_q}」明确口径" if has_gap else "", "safe_fallback": "正式文件落库前请按现行基准保守答复。" if has_gap else ""}
            if "follow_target" in payload:
                follow["original_gap"] = {"target_gap": payload["follow_target"]["gap"], "status": "filled", "citation_indices": [len(refs)]}
            decided = any(d["document"]["kind"] == "verification_decision" for d in documents)
            conflicts = [{"summary": "【离线模拟】检测到同范围多份通知口径待负责人裁决", "scope": "retail-applications", "citation_indices": [1, 2], "status": "unresolved", "resolution_citation_indices": []}] if ("冲突" in question and len(refs) >= 2 and not decided) else []
            return Response(encoded({"blocks": blocks, "citations": refs, "conflict_candidates": conflicts, "follow_candidate": follow}))
        if "conflict_candidates" in system:
            conflicts = [{"summary": "【离线模拟】两份证据需负责人核验", "scope": "retail-applications", "citation_indices": [1, 2]}] if len(refs) >= 2 else []
            return Response(encoded({"blocks": [{"kind": "conclusion", "text": "【离线模拟】核验模式分块引用输出。", "citation_indices": list(range(1, len(refs) + 1))}], "citations": refs, "conflict_candidates": conflicts}))
        if '"blocks"' in system:
            return Response(encoded({"blocks": [{"kind": "conclusion", "text": "【离线模拟】仅验证分块和引用对应，不判断业务结论。", "citation_indices": list(range(1, len(refs) + 1))}], "citations": refs}))
        return Response(json.dumps({"answer": "【离线模拟】仅验证当前证据指针和保存流程，不判断业务结论。", "citations": refs}, ensure_ascii=False))


class ResumeApp:
    def __init__(self, qa, pending, intake, publication, registry):
        self.qa, self.pending, self.intake, self.publication, self.registry = qa, pending, intake, publication, registry
        self.db = qa.sources.connection
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS app_issue_bindings(issue_id TEXT PRIMARY KEY, record_id TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS app_resume_attempts(attempt_id TEXT PRIMARY KEY, payload TEXT NOT NULL);
        """)

    def identity(self, auth, now):
        if not isinstance(auth, dict) or set(auth) != {"principal_id", "authenticated"} or auth["authenticated"] is not True:
            return None
        principal = auth["principal_id"]
        grant = self.registry.snapshot(principal)
        if not grant or not grant["active"] or instant(now) < instant(grant["valid_from"]) or (grant["valid_to"] and instant(now) >= instant(grant["valid_to"])):
            return None
        return {"current_principal_id": principal, "current_read_scopes": grant["read_scopes"], "now": now}

    def bound(self, issue_id, auth, now):
        identity = self.identity(auth, now)
        if identity is None: return None
        row = self.db.execute("SELECT record_id,created_at FROM app_issue_bindings WHERE issue_id=?", (issue_id,)).fetchone()
        if row is None or instant(row[1]) > instant(now): return None
        original = self.qa.history.read_record(row[0], **identity)
        issue = self.pending.read_pending(issue_id, **identity)
        visible = self.qa.read_history(row[0], **identity)
        if original["status"] != "available" or issue["status"] != "available" or visible["status"] != "available": return None
        return original["record"], issue["record"], visible, identity

    def create(self, record_id, issue_id, gap, confirmation_scopes, *, auth, now):
        identity = self.identity(auth, now)
        if identity is None: return {"status": "unavailable", "model_calls": 0}
        original = self.qa.history.read_record(record_id, **identity)
        if original["status"] != "available" or self.qa.read_history(record_id, **identity)["status"] != "available":
            return {"status": "unavailable", "model_calls": 0}
        record = original["record"]
        row = self.db.execute("SELECT record_id FROM app_issue_bindings WHERE issue_id=?", (issue_id,)).fetchone()
        if row:
            # Existing identifiers are not an existence/conflict oracle. Check
            # the original history and pending issue through their public APIs
            # under this actor before exposing any binding comparison.
            if self.bound(issue_id, auth, now) is None:
                return {"status": "unavailable", "model_calls": 0}
            if row[0] != record_id:
                return {"status": "conflict", "model_calls": 0}
        issue = {"issue_id": issue_id, "owner_id": record["owner_id"], "question": record["question"], "gap": gap,
                 "required_confirmation_scopes": confirmation_scopes, "required_read_scopes": record["required_scopes"],
                 "evidence_refs": record["dependencies"], "created_at": now}
        value = self.pending.create_pending(issue, **identity)
        if value["status"] not in {"stored", "unchanged"}: return value
        try:
            with self.db:
                self.db.execute("INSERT OR IGNORE INTO app_issue_bindings VALUES (?,?,?)", (issue_id, record_id, now))
        except Exception: return {"status": "incomplete", "model_calls": 0}
        return {"status": "pending", "issue_id": issue_id, "model_calls": 0}

    def status(self, issue_id, *, auth, now):
        bound = self.bound(issue_id, auth, now)
        return {"status": "pending", "issue": deepcopy(bound[1]), "record_id": bound[0]["record_id"], "model_calls": 0} if bound else {"status": "unavailable", "model_calls": 0}

    def confirm(self, event, *, auth, now):
        if not self.bound(event["issue_id"], auth, now): return {"status": "unavailable", "model_calls": 0}
        return self.intake.submit(event, auth_context=auth, now=now)

    def publish(self, issue_id, command, *, auth, now):
        bound = self.bound(issue_id, auth, now)
        event = self.intake.read_event(command["event_id"], auth_context=auth, now=now)
        if not bound or event["status"] != "available" or event["record"]["event"]["issue_id"] != issue_id or command["source_item"]["document"]["project"] != bound[2]["project"]:
            return {"status": "unavailable", "model_calls": 0}
        prepared = self.publication.prepare_command(command, auth_context=auth, now=now)
        return self.publication.execute(command["command_id"], auth_context=auth, now=now) if prepared["status"] == "intent_recorded" else prepared

    def ready(self, issue_id, event_id, command_id, auth, now):
        bound = self.bound(issue_id, auth, now)
        if not bound: return None
        event = self.intake.read_event(event_id, auth_context=auth, now=now)
        publication = self.publication.read_command(command_id, auth_context=auth, now=now)
        if event["status"] != "available" or publication["status"] != "publication_linked": return None
        command = publication["intent"]["command"]
        if (event["record"]["event"]["issue_id"] != issue_id or event["record"]["principal_id"] != bound[0]["owner_id"]
                or command["event_id"] != event_id or command["source_item"]["document"]["project"] != bound[2]["project"]): return None
        receipt = publication["receipt"]
        current = self.qa.sources.read_current(receipt["source_key"], current_read_scopes=bound[3]["current_read_scopes"], now=now)
        if current["status"] != "available" or current["version_id"] != receipt["version_id"]: return None
        return bound, receipt

    def read_attempt(self, attempt_id, *, auth, now):
        if not isinstance(attempt_id, str) or not attempt_id.strip(): return {"status": "unavailable", "model_calls": 0}
        row = self.db.execute("SELECT payload FROM app_resume_attempts WHERE attempt_id=?", (attempt_id,)).fetchone()
        if row is None: return {"status": "unavailable", "model_calls": 0}
        value = json.loads(row[0])
        if instant(value["updated_at"]) > instant(now) or value["principal_id"] != auth.get("principal_id") or not self.ready(value["issue_id"], value["event_id"], value["command_id"], auth, now):
            return {"status": "unavailable", "model_calls": 0}
        result = {"status": value["status"], "attempt_id": attempt_id, "model_calls": 0, "original_model_calls": value["model_calls"]}
        if value["status"] == "completed":
            identity = self.identity(auth, now)
            answer = self.qa.read_history(value["new_record_id"], **identity)
            if answer["status"] != "available": return {"status": "unavailable", "model_calls": 0}
            result.update(answer=answer, original_record_id=value["original_record_id"], supplement=value["supplement"], meaning="new_answer_saved_not_adopted_or_issue_resolved")
        return result

    def resume(self, issue_id, event_id, command_id, attempt_id, *, auth, now):
        if not all(isinstance(v, str) and v.strip() for v in (issue_id, event_id, command_id, attempt_id)):
            return {"status": "unavailable", "model_calls": 0}
        ready = self.ready(issue_id, event_id, command_id, auth, now)
        if not ready: return {"status": "not_ready", "model_calls": 0}
        bound, receipt = ready
        old = self.db.execute("SELECT payload FROM app_resume_attempts WHERE attempt_id=?", (attempt_id,)).fetchone()
        if old:
            previous = json.loads(old[0])
            if any(previous[k] != v for k, v in (("issue_id", issue_id), ("event_id", event_id), ("command_id", command_id), ("principal_id", auth["principal_id"]))):
                return {"status": "unavailable", "model_calls": 0}
            return self.read_attempt(attempt_id, auth=auth, now=now)
        value = {"attempt_id": attempt_id, "issue_id": issue_id, "event_id": event_id, "command_id": command_id,
                 "principal_id": auth["principal_id"], "original_record_id": bound[0]["record_id"], "supplement": receipt,
                 "status": "started", "updated_at": now, "model_calls": "unknown"}
        try:
            with self.db: self.db.execute("INSERT INTO app_resume_attempts VALUES (?,?)", (attempt_id, encoded(value)))
        except Exception: return {"status": "incomplete", "model_calls": 0}
        # A crash from here leaves started: never automatically send it again.
        conversation = ({"conversation_record_ids": bound[2]["conversation_record_ids"]} if "conversation_record_ids" in bound[2] else {})
        if bound[2].get("answer_mode") == "linked": conversation["answer_mode"] = "linked"
        answer = self.qa.ask(bound[0]["question"], bound[2]["project"], bound[0]["session_id"], parent_record_ids=[bound[0]["record_id"]], **conversation, **bound[3])
        value.update(status="incomplete", model_calls=answer["model_calls"], new_record_id=answer.get("record_id"))
        if (answer["status"] == "saved" and self.ready(issue_id, event_id, command_id, auth, now)
                and any(ref["source_key"] == receipt["source_key"] and ref["version_id"] == receipt["version_id"] for ref in answer["citations"])):
            value["status"] = "completed"
        try:
            with self.db: self.db.execute("UPDATE app_resume_attempts SET payload=? WHERE attempt_id=?", (encoded(value), attempt_id))
        except Exception: return {"status": "incomplete", "attempt_id": attempt_id, "model_calls": answer["model_calls"]}
        result = self.read_attempt(attempt_id, auth=auth, now=now)
        result["model_calls"] = answer["model_calls"]
        return result
