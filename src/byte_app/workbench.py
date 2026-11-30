"""Small trusted-local terminal workbench; no business answers in its index."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from byte_eval.runner import AdapterInfo
from byte_core.sources import encoded
from .resume import EvidenceStub
from .resume_cli import application
from .gateway import REQUEST_LIMIT

ROOT = Path(__file__).resolve().parents[2]


def now():
    return datetime.now().astimezone().isoformat()


class Index:
    def __init__(self, runtime):
        self.db = sqlite3.connect(runtime / "workbench.sqlite3", isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS session(id TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS issues(id TEXT PRIMARY KEY, record_id TEXT NOT NULL, event_id TEXT, command_id TEXT, attempt_id TEXT);
        CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY, issue_id TEXT NOT NULL, status TEXT NOT NULL, new_record_id TEXT);
        CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY, mode TEXT NOT NULL, status TEXT NOT NULL);
        """)
        if self.db.execute("SELECT id FROM session").fetchone() is None:
            self.db.execute("INSERT INTO session VALUES (?)", (uuid4().hex,))

    def reserve(self, mode):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if mode == "gateway" and self.db.execute("SELECT COUNT(*) FROM calls WHERE mode='gateway'").fetchone()[0] >= REQUEST_LIMIT:
                raise RuntimeError("workspace_request_limit")
            identifier = uuid4().hex
            self.db.execute("INSERT INTO calls VALUES (?,?,'unknown')", (identifier, mode))
            self.db.execute("COMMIT")
            return identifier
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def count(self, mode):
        return self.db.execute("SELECT COUNT(*) FROM calls WHERE mode=?", (mode,)).fetchone()[0]


class LazyAdapter:
    """Reserve durably before construction/network; a restart cannot reset it."""
    def __init__(self, index, runtime, mode, factory=None):
        self.index, self.runtime, self.mode, self.factory = index, runtime, mode, factory
        self.adapter = None
        self.last_diagnostic = None
        self.info = (AdapterInfo(model="gpt-6.1-sol", adapter="configured-chat-completions", is_real=True,
                                 sampling={"reasoning_effort": "low"}, output_token_budget=1024)
                     if mode == "gateway" else EvidenceStub.info)

    def generate(self, messages):
        self.last_diagnostic = {"reservation_created":False, "outbound":"not_attempted", "reason":"operation_failed"}
        try:
            reservation = self.index.reserve(self.mode)
        except Exception as error:
            if str(error) == "workspace_request_limit": self.last_diagnostic["reason"] = "workspace_request_limit"
            raise
        self.last_diagnostic["reservation_created"] = True
        before = getattr(self.adapter, "outbound_count", 0) if self.adapter is not None else 0
        try:
            if self.adapter is None:
                if self.factory is not None: self.adapter = self.factory()
                elif self.mode == "stub": self.adapter = EvidenceStub()
                else:
                    from .gateway import GatewayAdapter
                    self.adapter = GatewayAdapter(model="gpt-6.1-sol", reasoning_effort="low", max_completion_tokens=1024, timeout=60, max_requests=REQUEST_LIMIT)
            response = self.adapter.generate(messages)
            self.last_diagnostic["reason"] = "adapter_returned"
            self.index.db.execute("UPDATE calls SET status='returned' WHERE id=?", (reservation,))
            return response
        except Exception as error:
            safe = {"invalid_gateway_configuration","invalid_gateway_parameters","gateway_request_limit","gateway_http_error","gateway_transport_error","gateway_output_truncated","gateway_invalid_response","gateway_invalid_usage","gateway_response_too_large"}
            if str(error) in safe: self.last_diagnostic["reason"] = str(error)
            raise
        finally:
            # All credential-bearing transport work stays inside T11. Its public
            # calls are sanitized; the index never contains prompts or responses.
            if self.adapter is not None:
                count = getattr(self.adapter,"outbound_count",None)
                real = getattr(getattr(self.adapter,"info",None),"is_real",True)
                self.last_diagnostic["outbound"] = ("not_applicable" if not real else "unknown" if count is None else "attempted" if count > before else "not_attempted")
                calls = self.adapter.calls
                if calls and isinstance(calls[-1],dict) and type(calls[-1].get("http_status")) is int:
                    self.last_diagnostic["http_status"] = calls[-1]["http_status"]
                (self.runtime / "traces" / (reservation + "-adapter.json")).write_text(json.dumps(self.adapter.calls, ensure_ascii=False, indent=2), encoding="utf8")


def bootstrap(runtime):
    runtime.mkdir(parents=True, exist_ok=True)
    path = runtime / "operator.json"
    if not path.exists():
        start = now()
        config = {"operator": "personal-local", "principals": {"personal-local": {
            "confirmation": {"active": True, "read_scopes": ["A"], "confirmation_scopes": ["A"], "valid_from": start, "valid_to": None, "revision": "local-c1"},
            "publication": {"active": True, "projects": ["A"], "namespaces": ["synthetic-workbench"], "read_scopes": ["A"], "grantable_read_scopes": ["A"], "valid_from": start, "valid_to": None, "revision": "local-p1"}}}}
        with path.open("x", encoding="utf8") as handle: json.dump(config, handle, ensure_ascii=False, indent=2)


def source_item(title, text, principal, clock, project="A"):
    identifier = uuid4().hex
    return {"source_key": {"namespace": "synthetic-workbench", "upstream_source_id": identifier},
            "document": {"id": identifier, "title": title, "project": project, "kind": "personal_synthetic_text", "published_at": clock,
                         "effective_from": clock, "logical_source_id": identifier, "paragraphs": [{"id": identifier + "#p1", "text": text}],
                         "content_sha256": hashlib.sha256(text.encode("utf8")).hexdigest()},
            "trusted_source": {"issuer_authenticated": True, "publication_class": "personal_input", "publisher_id": principal,
                               "authorized_scope": [project], "provenance": "trusted local personal input", "confirmation_status": "not_organization_approval"},
            "read_scopes": [project], "ingested_at": clock}


class Workbench:
    def __init__(self, runtime, *, mode="stub", reader=input, writer=print, factory=None):
        self.runtime, self.mode, self.read, self.write = Path(runtime), mode, reader, writer
        bootstrap(self.runtime)
        self.index = Index(self.runtime)
        self.adapter = LazyAdapter(self.index, self.runtime, mode, factory)

    def identity(self, app, auth):
        return app.identity(auth, now())

    def select_record(self, app, auth):
        rows = list(self.index.db.execute("SELECT id FROM records ORDER BY rowid"))
        if not rows: self.write("暂无历史，请先导入资料并提问。"); return None
        available = {}
        for number, row in enumerate(rows, 1):
            identity = self.identity(app, auth)
            value = app.qa.read_history(row["id"], **identity) if identity else {"status": "unavailable"}
            if value["status"] == "available":
                self.write(f"{number}. {value['question']}")
                available[str(number)] = row["id"]
            else: self.write(f"{number}. 当前不可用")
        return available.get(self.read("选择历史序号（空输入取消）：").strip())

    def select_issue(self, app, auth):
        rows = list(self.index.db.execute("SELECT * FROM issues ORDER BY rowid"))
        if not rows: self.write("暂无待确认事项。"); return None
        available = {}
        for number, row in enumerate(rows, 1):
            value = app.status(row["id"], auth=auth, now=now())
            if value["status"] == "pending":
                self.write(f"{number}. 待确认：{value['issue']['gap']}；原问题：{value['issue']['question']}")
                available[str(number)] = dict(row)
            else: self.write(f"{number}. 当前不可用")
        return available.get(self.read("选择事项序号（空输入取消）：").strip())

    def text_input(self):
        title = self.read("资料标题（空输入取消）：").strip()
        if not title: return None
        path = self.read("UTF-8 文本文件路径（空输入取消）：").strip().strip('"')
        if not path: return None
        try: text = Path(path).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError): self.write("无法读取 UTF-8 文件，操作已取消。"); return None
        if not text.strip(): self.write("文件为空，操作已取消。"); return None
        self.write("完整正文预览：\n" + text)
        self.write("身份：本人合成资料输入；不是组织批准。")
        return title, text

    def show_answer(self, app, auth, record_id, *, full=False):
        identity = self.identity(app, auth)
        value = app.qa.read_history(record_id, **identity) if identity else {"status": "unavailable"}
        if value["status"] != "available": self.write("当前无权读取该回答。"); return None
        self.write(f"问题：{value['question']}\n回答：{value['answer']}\n记录：{record_id}")
        for number, ref in enumerate(value["citations"], 1):
            self.write(f"引用 {number}：版本 {ref['version_id']} / 段落 {ref['paragraph_id']}")
            if full: self.show_citation(app, auth, record_id, number - 1)
        self.write("已保存不等于用户采用或业务解决；请核对条件与仍待确认事项。")
        return value

    def show_citation(self, app, auth, record_id, number):
        identity = self.identity(app, auth)
        value = app.qa.open_citation(record_id, number, **identity) if identity else {"status": "unavailable"}
        if value["status"] != "available": self.write("当前无权展开该引用。"); return
        current = app.qa.sources.read_current(value["reference"]["source_key"], current_read_scopes=identity["current_read_scopes"], now=now())
        if current["status"] != "available": self.write("当前来源不可用。"); return
        source = value["source"]
        self.write(f"当前来源标题：{current['document']['title']}；当前登记身份：{current['trusted_source']['publication_class']} / {current['trusted_source']['publisher_id']}\n引用原版本：{source['version_id']}；段落：{source['paragraph']['id']}\n发布时间：{source['published_at']}；生效：{source['effective_from']}；接入：{source['ingested_at']}\n原文：{source['paragraph']['text']}")

    def action(self, choice, app, auth):
        identity = self.identity(app, auth)
        if identity is None: self.write("本人授权当前不可用。"); return
        if choice == "1":
            data = self.text_input()
            if not data: return
            if self.read("本地受控导入，输入‘导入’确认（其他取消）：").strip() != "导入": self.write("已取消导入。"); return
            item = source_item(*data, auth["principal_id"], now())
            result = app.qa.sources.publish_batch([item])
            self.write("已导入本人资料。" if result["status"] == "published" else "导入未完成。")
        elif choice == "2":
            question = self.read("请输入任意问题（空输入取消）：").strip()
            if not question: return
            session = self.index.db.execute("SELECT id FROM session").fetchone()[0]
            result = app.qa.ask(question, "A", session, **self.identity(app, auth))
            if result["status"] == "saved":
                self.index.db.execute("INSERT OR IGNORE INTO records VALUES (?)", (result["record_id"],))
                self.show_answer(app, auth, result["record_id"])
            else: self.write(f"未保存回答：{result['status']}；模型入口次数 {result['model_calls']}。无资料、授权不足或失败时不会编造答案。")
        elif choice == "3":
            rid = self.select_record(app, auth)
            if not rid or not self.show_answer(app, auth, rid): return
            selected = self.read("展开引用序号（空输入返回）：").strip()
            if selected.isdigit(): self.show_citation(app, auth, rid, int(selected) - 1)
        elif choice == "4":
            rid = self.select_record(app, auth)
            if not rid: return
            gap = self.read("明确填写待确认缺口（空输入取消；不会自动识别）：").strip()
            if not gap: return
            issue_id = uuid4().hex
            result = app.create(rid, issue_id, gap, ["A"], auth=auth, now=now())
            if result["status"] == "pending":
                self.index.db.execute("INSERT INTO issues(id,record_id) VALUES (?,?)", (issue_id, rid))
                self.write("已建立待确认事项，尚无确认输入或发布。")
            else: self.write("事项创建未完成或当前不可用。")
        elif choice == "5":
            issue = self.select_issue(app, auth)
            if not issue: return
            if issue["event_id"]:
                event = app.intake.read_event(issue["event_id"], auth_context=auth, now=now())
                if event["status"] == "available": self.write("已记录本人输入：" + event["record"]["event"]["statement"] + "；这不等于已发布或已解决。")
                else: self.write("已有输入当前不可读。")
                return
            statement = self.read("本人显式补充 statement（空输入取消；不是组织批准）：").strip()
            if not statement: return
            event_id = uuid4().hex
            clock = now()
            result = app.confirm({"event_id": event_id, "issue_id": issue["id"], "statement": statement, "occurred_at": clock}, auth=auth, now=clock)
            if result["status"] in {"input_recorded", "unchanged"}:
                self.index.db.execute("UPDATE issues SET event_id=? WHERE id=?", (event_id, issue["id"]))
                self.write("本人输入已记录；完整正文仍需独立预览并发布。")
            else: self.write("输入未记录或授权不可用。")
        elif choice == "6":
            issue = self.select_issue(app, auth)
            if not issue: return
            if not issue["event_id"]: self.write("请先记录本人显式输入。"); return
            event = app.intake.read_event(issue["event_id"], auth_context=auth, now=now())
            if event["status"] != "available": self.write("输入当前不可用。"); return
            if issue["command_id"]:
                value = app.publication.read_command(issue["command_id"], auth_context=auth, now=now())
                self.write("该独立发布指令状态：" + value["status"] + "；不会自动重试。可新建事项开展另一轮明确输入。")
                return
            data = self.text_input()
            if not data: return
            if self.read("独立发布：输入‘发布’确认上述完整正文（其他取消）：").strip() != "发布": self.write("已取消发布，尚未产生补充来源。"); return
            clock, command_id = now(), uuid4().hex
            command = {"command_id": command_id, "event_id": issue["event_id"], "created_at": clock,
                       "source_item": source_item(*data, auth["principal_id"], clock)}
            self.index.db.execute("UPDATE issues SET command_id=? WHERE id=?", (command_id, issue["id"]))
            (self.runtime / "traces" / (command_id + "-publication.json")).write_text(encoded(command), encoding="utf8")
            value = app.publish(issue["id"], command, auth=auth, now=clock)
            self.write("独立发布状态：" + value["status"] + "；本人输入不代表组织批准。")
        elif choice == "7":
            issue = self.select_issue(app, auth)
            if not issue: return
            if not issue["event_id"] or not issue["command_id"]: self.write("尚未就绪：需要本人输入和关联的独立发布，零模型调用。"); return
            attempt = issue["attempt_id"]
            if attempt:
                value = app.read_attempt(attempt, auth=auth, now=now())
                if value["status"] != "completed":
                    self.write("上次尝试未完成/结果未知或当前不可用；同 ID 不自动重试。")
                    if self.read("确需重新生成，请输入‘新尝试’（其他取消）：").strip() != "新尝试": return
                    attempt = None
            if not attempt:
                attempt = uuid4().hex
                self.index.db.execute("INSERT INTO attempts(id,issue_id,status) VALUES (?,?,'unknown')", (attempt, issue["id"]))
                self.index.db.execute("UPDATE issues SET attempt_id=? WHERE id=?", (attempt, issue["id"]))
            value = app.resume(issue["id"], issue["event_id"], issue["command_id"], attempt, auth=auth, now=now())
            rid = value.get("answer", {}).get("record_id")
            self.index.db.execute("UPDATE attempts SET status=?,new_record_id=? WHERE id=?", (value["status"], rid, attempt))
            if rid: self.index.db.execute("INSERT OR IGNORE INTO records VALUES (?)", (rid,))
            self.write(f"恢复状态：{value['status']}；本次模型入口次数 {value['model_calls']}。")
            if value["status"] == "completed": self.show_answer(app, auth, rid)
        elif choice == "8":
            issue = self.select_issue(app, auth)
            if not issue or not issue["attempt_id"]: self.write("暂无可比较的新回答。"); return
            value = app.read_attempt(issue["attempt_id"], auth=auth, now=now())
            if value["status"] != "completed": self.write("新旧对照当前不可用或未完成。"); return
            self.write("—— 原回答与原引用 ——")
            old = self.show_answer(app, auth, value["original_record_id"], full=True)
            if not old: return
            self.write("—— 新回答与本次引用 ——")
            new = self.show_answer(app, auth, value["answer"]["record_id"], full=True)
            if new:
                added = {encoded(r) for r in new["citations"]} - {encoded(r) for r in old["citations"]}
                self.write(f"新增引用绑定 {len(added)} 条；原记录 {value['original_record_id']} → 新记录 {new['record_id']}。引用变化不证明语义结论改变；仍需本人核对范围和未决条件，事项仍为待确认。")
        else: self.write("请选择菜单中的序号。")

    def run(self):
        self.write("byte 本人知识工作台｜项目A｜可信单机配置，不是生产认证。")
        self.write("模式：" + ("离线模拟，只验证流程，不能回答业务问题。" if self.mode == "stub" else f"真实网关：仅允许合成资料外发；每工作区跨重开最多{REQUEST_LIMIT}个保守请求预留，失败也占用，无自动重试。"))
        self.write("导入/补充均为本人资料，不能冒充真实组织审批。空输入可取消，EOF 安全退出。")
        try:
            while True:
                self.write("\n1 导入文本  2 任意提问  3 历史/引用  4 建待确认\n5 事项/本人输入  6 预览独立发布  7 恢复原问题  8 新旧对照  0 退出")
                choice = self.read("选择：").strip()
                if choice == "0": break
                if not choice: continue
                try:
                    config = json.loads((self.runtime / "operator.json").read_text(encoding="utf8"))
                    with application(self.runtime, config, self.adapter, self.mode == "gateway") as (app, auth):
                        # Let the frozen context manager exit normally even on
                        # local UI/index faults, so its writer is closed too.
                        try: self.action(choice, app, auth)
                        except EOFError: break
                        except Exception: self.write("操作未完成，可能涉及授权、输入、模型或保存故障；已记录的未知尝试不会自动重跑。错误详情不回显凭据。")
                except EOFError: break
                except Exception: self.write("操作未完成，可能涉及授权、输入、模型或保存故障；已记录的未知尝试不会自动重跑。错误详情不回显凭据。")
        except (EOFError, KeyboardInterrupt): pass
        finally:
            self.write(f"已保存工作区；本模式保守调用预留 {self.index.count(self.mode)} 次。下次同名工作区可继续。")
            self.index.db.close()
        return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="中文本人合成知识终端工作台")
    parser.add_argument("--workspace", default="default")
    parser.add_argument("--adapter", choices=("stub", "gateway"), default="stub")
    parser.add_argument("--allow-real", action="store_true")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[\w-]{1,64}", args.workspace): parser.error("工作区名称仅允许文字、数字、下划线或短横线")
    if args.adapter == "gateway" and not args.allow_real:
        print("真实模式需要显式 --allow-real；未读取网关配置，零网络请求。")
        return 2
    runtime = ROOT / ".coordination/runtime/workbench" / args.workspace
    return Workbench(runtime, mode=args.adapter).run()
