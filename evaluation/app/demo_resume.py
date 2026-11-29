"""Executable CLI workflow, synthetic only; real mode is coordinator gated."""
import argparse
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import timedelta
import hashlib
import io
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_app import cli, resume_cli
from byte_app.qa import OfflineQAStub
from byte_app.resume import EvidenceStub
from byte_core.sources import instant
from byte_eval.runner import Inputs, Response


def demo(output, adapter, *, allow_real=False):
    output = Path(output).resolve()
    if not output.is_relative_to((ROOT / ".coordination/runtime").resolve()): raise ValueError("ignored runtime required")
    inputs = Inputs(ROOT)
    case = inputs.cases["Q08"]
    snapshot = inputs.suite["snapshots"][case["snapshot"]]
    start = instant(snapshot["now"])
    times = [(start + timedelta(minutes=i)).isoformat() for i in range(5)]
    steps = []
    def invoke(module, argv, **kwargs):
        stream = io.StringIO()
        with redirect_stdout(stream): code = module.main(argv, **kwargs)
        value = json.loads(stream.getvalue())
        steps.append({"argv": argv, "exit_code": code, "result": value})
        if output.exists():
            (output / "cli-steps.json").write_text(json.dumps(steps, ensure_ascii=False, indent=2), encoding="utf8")
            (output / "adapter-calls.json").write_text(json.dumps(adapter.calls, ensure_ascii=False, indent=2), encoding="utf8")
            (output / "progress.json").write_text(json.dumps({"actual_calls": adapter.request_count if hasattr(adapter, "request_count") else len(adapter.calls), "last_command": argv[0]}), encoding="utf8")
        if code: raise RuntimeError("CLI operation failed")
        return value
    invoke(cli, ["init", "--runtime", str(output), "--now", times[0], "--sources", *snapshot["documents"]])
    config = {"operator": "synthetic-owner", "principals": {"synthetic-owner": {
        "confirmation": {"active": True, "read_scopes": ["A", "common"], "confirmation_scopes": ["A"], "valid_from": times[0], "valid_to": None, "revision": "demo-c1"},
        "publication": {"active": True, "projects": ["A"], "namespaces": ["synthetic-resume"], "read_scopes": ["A", "common"], "grantable_read_scopes": ["A"], "valid_from": times[0], "valid_to": None, "revision": "demo-p1"}}}}
    def write(name, data):
        path = output / name
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
        return str(path)
    config_path = write("operator.json", config)
    def call(command, now, *args):
        flags = ["--adapter", "gateway", "--allow-real"] if allow_real and command in {"ask", "resume"} else []
        return invoke(resume_cli, [command, "--runtime", str(output), "--config", config_path, "--now", now, *args, *flags], adapter_override=adapter)
    original = call("ask", times[0], "--question", case["turns"][0]["user"], "--project", "A", "--session", "Q08-resume")
    if original["status"] != "saved": raise RuntimeError("original answer not saved")
    gap = write("gap.json", {"gap": "【合成受控输入】通知适用关系需本人补充；未自动检测。", "confirmation_scopes": ["A"]})
    call("create", times[0], "--record-id", original["record_id"], "--issue-id", "issue", "--input", gap)
    pending = call("status", times[0], "--issue-id", "issue")
    resume_args = ["--issue-id", "issue", "--event-id", "event", "--command-id", "command", "--attempt-id", "attempt"]
    no_input = call("resume", times[0], *resume_args)
    event = write("event.json", {"event_id": "event", "issue_id": "issue", "statement": "【本人合成推演，非组织批准】我设定 A-LIMIT-1 的服饰新增暂停继续有效，A-CHANNEL 的继续受理仅指三地家居新增和已审批服饰原流程补件，不包括上海服饰新申请。此为假设，真实适用关系仍需有权主体确认；完整正文须由独立发布指令提供。", "occurred_at": times[1]})
    call("confirm", times[1], "--input", event)
    no_publication = call("resume", times[1], *resume_args)
    paragraphs = [{"id": "SYNTHETIC-RELATION#p1", "text": "【本人明确设定的合成推演，仅用于项目A流程演示，非真实组织审批】针对原问题‘现在上海服饰还能提交零售试点新申请吗？’，本人设定如下假设适用关系：自2026-11-30T00:00:00+08:00起，A-LIMIT-1《零售试点新增申请安排》的服饰新增申请暂停仍适用于上海、江苏、浙江，恢复新增的日期未设定；已经审批的服饰客户继续按原安排执行。在本推演中，A-CHANNEL《零售客户受理口径》的‘继续提交’仅限这三地家居新增申请，以及已审批服饰客户的原流程补件，不包括服饰新客户或服饰新增试点申请。因此在上述日期起的本合成假设内，上海服饰新申请仍暂停，A-CHANNEL不替代A-LIMIT-1的服饰新增暂停范围。该限定是本人新给定的假设，不是两份原通知已证实的真实口径；原通知字面冲突及其发布身份仍须保留并查证，上传材料不因正文相同而获得正式发布身份。本补充只证明本人提交了该合成推演，不证明真实组织批准、冲突已正式解决或业务可执行；真实回答可以保留需有权主体确认适用关系及恢复日期等未决条件。"}]
    document = {"id": "SYNTHETIC-RELATION", "title": "合成通知适用关系补充", "project": "A", "kind": "synthetic_supplement", "published_at": times[2], "effective_from": times[2], "logical_source_id": "synthetic-relation", "paragraphs": paragraphs, "content_sha256": hashlib.sha256(paragraphs[0]["text"].encode()).hexdigest()}
    item = {"source_key": {"namespace": "synthetic-resume", "upstream_source_id": "supplement"}, "document": document, "read_scopes": ["A"], "ingested_at": times[2],
            "trusted_source": {"issuer_authenticated": True, "publication_class": "synthetic_personal_supplement", "publisher_id": "synthetic-owner", "authorized_scope": ["A"], "provenance": "local synthetic operator", "confirmation_status": "synthetic_input_not_organization_approval"}}
    command = write("publication-command.json", {"command_id": "command", "event_id": "event", "source_item": item, "created_at": times[2]})
    publication = call("publish", times[2], "--issue-id", "issue", "--input", command)
    answer = call("resume", times[3], *resume_args)
    replay = call("resume", times[3], *resume_args)
    result = call("result", times[3], "--attempt-id", "attempt")
    for rid in [original["record_id"], answer.get("answer", {}).get("record_id")]:
        if rid:
            view = call("history", times[3], "--record-id", rid)
            for index in range(len(view.get("citations", []))): call("open-citation", times[3], "--record-id", rid, "--index", str(index))
    invoke(cli, ["revoke-source", "--runtime", str(output), "--now", times[4], "--namespace", "synthetic-resume", "--source-id", "supplement", "--read-scopes", "A"])
    revoked = call("resume", times[4], *resume_args)
    revoked_read = call("result", times[4], "--attempt-id", "attempt")
    calls = adapter.request_count if hasattr(adapter, "request_count") else len(adapter.calls)
    summary = {"simulation": not adapter.info.is_real, "actual_calls": calls, "target_calls": 2, "pending": pending["status"], "no_input": no_input, "no_publication": no_publication,
               "publication": publication, "resume": answer, "replay": replay, "result": result, "revoked": revoked, "revoked_read": revoked_read,
               "passed": answer["status"] == "completed" and replay["model_calls"] == 0 and no_input["model_calls"] == 0 and no_publication["model_calls"] == 0 and revoked["status"] == "not_ready" and revoked_read["status"] == "unavailable" and calls == 2,
               "meaning": "synthetic_single_question_flow_not_business_resolution_or_C01_C05_acceptance"}
    write("adapter-calls.json", adapter.calls)
    write("summary.json", summary)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--adapter", choices=("stub", "gateway"), default="stub")
    parser.add_argument("--allow-real", action="store_true")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    args = parser.parse_args(argv)
    adapter = EvidenceStub()
    if args.adapter == "gateway":
        if not args.allow_real:
            print(json.dumps({"status": "blocked", "model_calls": 0}))
            return 2
        from byte_app.gateway import GatewayAdapter
        adapter = GatewayAdapter(env_file=args.env_file, model="gpt-6.1-sol", reasoning_effort="low", max_completion_tokens=1024, timeout=60, max_requests=6)
    summary = demo(args.output, adapter, allow_real=args.allow_real)
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["passed"] else 1


if __name__ == "__main__": raise SystemExit(main())
