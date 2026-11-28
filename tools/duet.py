"""Bounded two-session controller. Standard library only; approval is opt-in."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]


class Halt(RuntimeError):
    pass


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = path.open("a+b")
    stream.seek(0, 2)
    if stream.tell() == 0:
        stream.write(b"0")
        stream.flush()
    stream.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        stream.close()
        raise Halt("已有调度进程持有锁；不要同时在 App/CLI 中手动驱动这两个对话。") from exc
    try:
        yield
    finally:
        stream.close()  # OS releases the lock even after a process crash.


def config(root):
    return read(root / ".coordination/config.json")


def fingerprint(root):
    cfg = config(root)
    paths = set()
    for entry in cfg["frozen"]:
        path = root / entry
        if not path.exists():
            raise Halt(f"冻结文件缺失：{entry}")
        paths.update(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else paths.add(path)
    manifest = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(paths)}
    digest = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    return digest, manifest


def git(root, *args):
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise Halt(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def changes(root):
    def names(*args):
        result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True)
        return {p.decode("utf-8") for p in result.stdout.split(b"\0") if p}
    return names("diff", "--name-only", "-z") | names("diff", "--cached", "--name-only", "-z") | names("ls-files", "--others", "--exclude-standard", "-z")


def allowed_change(path, prefixes):
    p = Path(path)
    sensitive = p.name == ".env" or p.name.startswith(".env.") or p.suffix.lower() in [".pem", ".key", ".p12"]
    return not sensitive and not p.is_absolute() and ".." not in p.parts and any(path.startswith(v) for v in prefixes)


def codex_command():
    # Avoid cmd.exe argument interpolation; run the installed JS entrypoint directly.
    wrapper = shutil.which("codex.cmd") if os.name == "nt" else shutil.which("codex")
    if not wrapper:
        raise Halt("找不到 codex；请在安装了 Codex CLI 的终端运行。")
    if os.name == "nt":
        entry = Path(wrapper).parent / "node_modules/@openai/codex/bin/codex.js"
        node = shutil.which("node")
        if not entry.is_file() or not node:
            raise Halt("找不到 npm Codex 入口或 Node。")
        return [node, str(entry)]
    return [wrapper]


def response_schema():
    properties = {k: {"type": "string"} for k in
                  ["request_id", "task_id", "role", "expected_commit", "summary"]}
    properties["decision"] = {"type": "string", "enum": ["ACK", "READY", "PASS", "REJECT", "ESCALATE"]}
    for key in ["evidence", "issues"]:
        properties[key] = {"type": "array", "items": {"type": "string"}}
    return {"type": "object", "additionalProperties": False, "properties": properties, "required": list(properties)}


def validate_result(value, request):
    if not isinstance(value, dict) or set(value) != set(response_schema()["properties"]):
        raise Halt("回复 JSON 字段不完整或含额外字段。")
    for key, schema in response_schema()["properties"].items():
        if schema["type"] == "string" and not isinstance(value[key], str):
            raise Halt(f"回复字段类型错误：{key}")
        if schema["type"] == "array" and (not isinstance(value[key], list) or not all(isinstance(x, str) for x in value[key])):
            raise Halt(f"回复字段类型错误：{key}")
    for key in ["request_id", "task_id", "role", "expected_commit"]:
        if value[key] != request[key]:
            raise Halt(f"过期或错误路由回复：{key}")
    decisions = ["ACK"] if request["task_id"] == "COMM" else (["READY", "ESCALATE"] if request["role"] == "developer" else ["PASS", "REJECT", "ESCALATE"])
    if value["decision"] not in decisions:
        raise Halt("角色或任务不允许此结论。")
    if value["decision"] in ["READY", "PASS", "REJECT"] and not value["evidence"]:
        raise Halt("交付或评审结论缺少证据。")
    if value["decision"] in ["REJECT", "ESCALATE"] and not value["issues"]:
        raise Halt("拒绝或升级必须说明问题。")
    if value["decision"] in ["PASS", "ACK"] and value["issues"]:
        raise Halt("PASS/ACK 不能同时包含未解决问题。")
    return value


def parse_events(path, expected_thread):
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    starts = [e.get("thread_id") for e in events if e.get("type") == "thread.started"]
    if starts != [expected_thread] or not any(e.get("type") == "turn.completed" for e in events):
        raise Halt("缺少匹配 thread.started/turn.completed；不能视为成功。")
    if any(e.get("type") in ["turn.failed", "error"] for e in events):
        raise Halt("Codex 返回失败事件。")
    return events


def invoke(root, role, task_id, commit, prompt, cwd=None, timeout=None):
    cfg = config(root)
    request = {"request_id": uuid.uuid4().hex, "task_id": task_id, "role": role, "expected_commit": commit}
    folder = root / ".coordination/runtime" / request["request_id"]
    folder.mkdir(parents=True)
    write(folder / "request.json", {**request, "thread_id": cfg["threads"][role], "created_at": now(), "prompt": prompt})
    write(folder / "schema.json", response_schema())
    text = prompt + "\n\n本轮标识：" + json.dumps(request, ensure_ascii=False) + "\n最终仅返回 schema 规定的 JSON，标识字段原样回显。"
    sandbox = "workspace-write" if role == "developer" and task_id != "COMM" else "read-only"
    command = codex_command() + ["exec", "--sandbox", sandbox, "-C", str(cwd or root), "resume", cfg["threads"][role], "--skip-git-repo-check", "--json", "--output-schema", str(folder / "schema.json"), "-o", str(folder / "result.json"), "-"]
    env = os.environ.copy()
    env.pop("CODEX_THREAD_ID", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    with (folder / "events.jsonl").open("w", encoding="utf-8") as out, (folder / "stderr.log").open("w", encoding="utf-8") as err:
        proc = subprocess.Popen(command, cwd=root, stdin=subprocess.PIPE, stdout=out, stderr=err, text=True, encoding="utf-8", env=env)
        write(folder / "process.json", {"pid": proc.pid, "started_at": now()})
        try:
            proc.communicate(text, timeout=timeout or cfg["limits"]["turn_seconds"])
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            termination = {"pid": proc.pid, "at": now(), "tree_exit_confirmed": False}
            if os.name == "nt":
                try:
                    killed = subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10)
                    termination["taskkill_returncode"] = killed.returncode
                    termination["tree_exit_confirmed"] = killed.returncode == 0
                except (subprocess.TimeoutExpired, OSError) as exc:
                    termination["error"] = type(exc).__name__
            else:
                proc.kill()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                termination["tree_exit_confirmed"] = False
            write(folder / "termination.json", termination)
            if not termination["tree_exit_confirmed"]:
                write(root / ".coordination/runtime/uncertain-process.json", termination)
            raise Halt(f"执行中断，需核对现场后 recover：{folder}")
    write(folder / "exit.json", {"returncode": proc.returncode, "finished_at": now()})
    if proc.returncode:
        raise Halt(f"Codex 退出码 {proc.returncode}；查看 {folder / 'stderr.log'}")
    parse_events(folder / "events.jsonl", cfg["threads"][role])
    result = validate_result(read(folder / "result.json"), request)
    return result, str(folder.relative_to(root))


def approval_check(root):
    if (root / ".coordination/runtime/uncertain-process.json").exists():
        raise Halt("上次进程树退出未确认；先核对并终止记录中的进程，再由操作者归档 uncertain-process.json，不能直接恢复。")
    path = root / ".coordination/approval.json"
    if not path.exists():
        raise Halt("AWAITING_APPROVAL：尚未获批，未派发任务。")
    approval = read(path)
    if approval.get("approved_by") != "sumire" or approval.get("fingerprint") != fingerprint(root)[0]:
        raise Halt("审批无效或冻结内容已变化；需要重新审阅。")
    return approval


def state_load(root):
    path = root / ".coordination/state.json"
    if path.exists():
        return read(path)
    approval = approval_check(root)
    if approval.get("run_started"):
        raise Halt("批次已启动但状态丢失；从 runtime/checkpoints 核对恢复，不能重置预算。")
    head = git(root, "rev-parse", "HEAD")
    if head != approval["base_commit"]:
        raise Halt("首次运行 HEAD 必须等于审批提交，不能接纳审批后的额外提交。")
    return {"task_index": 0, "phase": "developer", "revisions": 0, "status": "ready", "head": head, "feedback": None, "completed": [], "agent_turns": 0}


def state_save(root, state):
    approval_path = root / ".coordination/approval.json"
    if approval_path.exists():
        approval = read(approval_path)
        if not approval.get("run_started"):
            approval["run_started"] = now()
            write(approval_path, approval)
    write(root / ".coordination/runtime/checkpoints" / (str(time.time_ns()) + ".json"), state)
    write(root / ".coordination/state.json", state)


def prepare_app(root, probe_role=None):
    """Prepare one durable outbox item; the App coordinator sends it with native tools."""
    cfg = config(root)
    state = None
    if probe_role:
        if (root / ".coordination/state.json").exists() and read(root / ".coordination/state.json").get("status") == "inflight":
            raise Halt("业务请求尚在执行，禁止插入通信探针。")
        role, task_id, commit, cwd = probe_role, "COMM", "communication-only", root
        prompt = "sumire 已授权通信测试。只回显标识，decision=ACK，summary=通信成功，evidence=[]，issues=[]。不要调用工具，不读写文件，不开始开发、评测或派发消息。"
    else:
        approval = approval_check(root)
        state = state_load(root)
        if state["status"] in ["inflight", "blocked"]:
            raise Halt("有待处理请求或阻塞；不得重复发送。查看 state 与 runtime。")
        if changes(root) or git(root, "rev-parse", "HEAD") != state["head"]:
            raise Halt("工作区不干净或版本变化，先核对现场。")
        git(root, "merge-base", "--is-ancestor", approval["base_commit"], state["head"])
        if state["task_index"] >= len(cfg["tasks"]):
            state["status"] = "completed"
            state_save(root, state)
            return state
        state.setdefault("started_at_epoch", time.time())
        if (root / ".coordination/pause").exists() or state["agent_turns"] >= cfg["limits"]["max_agent_turns"] or time.time() - state["started_at_epoch"] >= cfg["limits"]["run_seconds"]:
            state["status"] = "paused"
            state_save(root, state)
            return state
        task = cfg["tasks"][state["task_index"]]
        role, task_id, commit, cwd = state["phase"], task["id"], state["head"], root
        if role == "reviewer":
            cwd = root / ".coordination/runtime/reviews" / (commit[:12] + "-" + uuid.uuid4().hex[:8])
            cwd.parent.mkdir(parents=True, exist_ok=True)
            git(root, "worktree", "add", "--detach", str(cwd), commit)
        prompt = (root / f".coordination/{role}.md").read_text(encoding="utf-8")
        prompt += "\n\n本轮 sumire 的审批已由程序核验：" + cfg["scope"]
        prompt += "\n旧文档的待审批文字是冻结的审批前快照；本批只按上述批准范围工作。"
        prompt += "\n任务：" + json.dumps(task, ensure_ascii=False)
        prompt += "\n上一轮交付/反馈：" + json.dumps(state["feedback"], ensure_ascii=False)
        prompt += "\n本轮所有代码读取与命令均使用指定目录（不要使用对话原 cwd）：" + str(cwd)
    request = {"request_id": uuid.uuid4().hex, "task_id": task_id, "role": role, "expected_commit": commit}
    prompt += "\n\n仅返回一个符合此 JSON Schema 的 JSON 对象：" + json.dumps(response_schema(), ensure_ascii=False)
    prompt += "\n本轮标识（必须原样回显）：" + json.dumps(request, ensure_ascii=False)
    deadline = time.time() + (120 if probe_role else cfg["limits"]["turn_seconds"])
    if state is not None:
        deadline = min(deadline, state["started_at_epoch"] + cfg["limits"]["run_seconds"])
    envelope = {**request, "thread_id": cfg["threads"][role], "created_at": now(), "deadline_epoch": deadline, "cwd": str(cwd), "fingerprint": fingerprint(root)[0], "prompt": prompt}
    folder = root / ".coordination/runtime" / request["request_id"]
    write(folder / "request.json", envelope)
    if state is not None:
        state.update(status="inflight", active_request=request["request_id"], agent_turns=state["agent_turns"] + 1)
        state_save(root, state)
    return {"transport": "app", "request_file": str(folder / "request.json"), **envelope}


def accept_app(root, request_id, result_file):
    if len(request_id) != 32 or any(c not in "0123456789abcdef" for c in request_id):
        raise Halt("非法 request_id。")
    folder = root / ".coordination/runtime" / request_id
    request = read(folder / "request.json")
    if fingerprint(root)[0] != request["fingerprint"]:
        raise Halt("请求发出后冻结文件发生变化；不能接受回复。")
    result = validate_result(read(result_file), request)
    if (folder / "accepted.json").exists():
        previous = read(folder / "accepted.json")
        if previous["result"] != result:
            raise Halt("重复接收的内容与原结果不同。")
        return {"status": "already_accepted", "request_id": request_id}
    if request["task_id"] == "COMM":
        if time.time() > request["deadline_epoch"]:
            write(folder / "late-response.json", result)
            raise Halt("通信回复超时，保留证据但不记通过。")
        write(folder / "accepted.json", {"result": result, "accepted_at": now(), "scope": "communication_only"})
        return {"status": "communication_passed", "request_id": request_id}
    approval_check(root)
    state = state_load(root)
    if state.get("last_completed_request") == request_id:
        # Crash after the atomic state write, before the auxiliary accepted record.
        if state.get("last_result") != result:
            raise Halt("重复结果不一致。")
    else:
        if state["status"] != "inflight" or state.get("active_request") != request_id or state["head"] != request["expected_commit"] or state["phase"] != request["role"]:
            raise Halt("回复不属于当前待处理任务。")
        if time.time() > request["deadline_epoch"]:
            write(folder / "late-response.json", result)
            state.update(status="blocked", feedback={"reason": "response_deadline_exceeded", "request_id": request_id, "action": "confirm target turn has stopped before recovery"})
            state_save(root, state)
            return state
        task = config(root)["tasks"][state["task_index"]]
        if request["role"] == "developer":
            if result["decision"] == "ESCALATE":
                state.update(status="blocked", feedback=result)
            else:
                state["head"] = commit_delivery(root, task, result, state["head"])
                state.update(phase="reviewer", feedback=result, status="ready")
        else:
            cwd = Path(request["cwd"])
            if changes(cwd) or changes(root) or git(cwd, "rev-parse", "HEAD") != state["head"] or git(root, "rev-parse", "HEAD") != state["head"]:
                raise Halt("评审版本或工作区变化，拒绝结果。")
            apply_review(state, result, config(root)["limits"]["max_revisions"])
        state.update(last_completed_request=request_id, last_result=result, last_artifact=str(folder.relative_to(root)))
        state.pop("active_request", None)
        if state["task_index"] >= len(config(root)["tasks"]):
            state["status"] = "completed"
        state_save(root, state)
    write(folder / "accepted.json", {"result": result, "accepted_at": now()})
    return state


def commit_delivery(root, task, result, before):
    if git(root, "rev-parse", "HEAD") != before:
        raise Halt("Developer 改变了 HEAD；保留现场，需人工核对。")
    changed = changes(root)
    forbidden = sorted(p for p in changed if not allowed_change(p, task["allowed_paths"]))
    forbidden += sorted(p for p in changed if (root / p).is_symlink())
    if forbidden:
        raise Halt("修改超出任务范围：" + ", ".join(forbidden))
    if changed:
        git(root, "add", "--", *sorted(changed))
        if any(not allowed_change(p, task["allowed_paths"]) for p in changes(root)):
            raise Halt("暂存后出现越界改动；不提交并保留现场。")
        git(root, "-c", "user.name=sumire", "-c", "user.email=sumire@localhost", "commit", "-m", f"feat(eval): implement {task['id']} delivery")
    return git(root, "rev-parse", "HEAD")


def apply_review(state, result, maximum):
    if result["decision"] == "PASS":
        state["completed"].append({"task_index": state["task_index"], "commit": state["head"], "evidence": result["evidence"]})
        state.update(task_index=state["task_index"] + 1, phase="developer", revisions=0, feedback=None, status="ready")
    elif result["decision"] == "REJECT" and state["revisions"] < maximum:
        state.update(phase="developer", revisions=state["revisions"] + 1, feedback=result, status="ready")
    else:
        state.update(status="blocked", feedback=result)


def run(root):
    approval = approval_check(root)
    cfg = config(root)
    state = state_load(root)
    if state["status"] in ["inflight", "blocked"]:
        raise Halt("当前状态需人工核对后 recover，禁止自动重复派发。")
    if changes(root) or git(root, "rev-parse", "HEAD") != state["head"]:
        raise Halt("工作区不干净或 HEAD 与记录不符；先核对现场。")
    git(root, "merge-base", "--is-ancestor", approval["base_commit"], state["head"])
    state.setdefault("started_at_epoch", time.time())
    deadline = time.monotonic() + max(0, cfg["limits"]["run_seconds"] - (time.time() - state["started_at_epoch"]))
    while state["task_index"] < len(cfg["tasks"]):
        approval_check(root)
        if (root / ".coordination/pause").exists() or time.monotonic() >= deadline or state["agent_turns"] >= cfg["limits"]["max_agent_turns"]:
            state["status"] = "paused"
            state_save(root, state)
            return state
        task = cfg["tasks"][state["task_index"]]
        role = state["phase"]
        cwd = root
        if role == "reviewer":
            cwd = root / ".coordination/runtime/reviews" / (state["head"][:12] + "-" + uuid.uuid4().hex[:8])
            cwd.parent.mkdir(parents=True, exist_ok=True)
            git(root, "worktree", "add", "--detach", str(cwd), state["head"])
        prompt = (root / f".coordination/{role}.md").read_text(encoding="utf-8")
        prompt += "\n\n本批授权范围：" + cfg["scope"] + "\n审批记录已由外部调度器核实。项目旧文档的待审文字是冻结的审批前快照，本轮只在上述已批准范围内工作。\n任务：" + json.dumps(task, ensure_ascii=False)
        prompt += "\n上一轮反馈：" + json.dumps(state["feedback"], ensure_ascii=False)
        prompt += "\n工作目录：" + str(cwd) + "\n不要改动调度器控制目录。"
        state.update(status="inflight", agent_turns=state["agent_turns"] + 1)
        state_save(root, state)
        result, artifact = invoke(root, role, task["id"], state["head"], prompt, cwd, max(1, min(cfg["limits"]["turn_seconds"], deadline - time.monotonic())))
        state["last_artifact"] = artifact
        approval_check(root)
        if role == "developer":
            if result["decision"] == "ESCALATE":
                state.update(status="blocked", feedback=result)
            else:
                state["head"] = commit_delivery(root, task, result, state["head"])
                state.update(phase="reviewer", feedback=result, status="ready")
        else:
            if changes(cwd) or git(cwd, "rev-parse", "HEAD") != state["head"] or changes(root) or git(root, "rev-parse", "HEAD") != state["head"]:
                raise Halt("评审期间工作区或版本发生变化；拒绝接受结果。")
            apply_review(state, result, cfg["limits"]["max_revisions"])
        state_save(root, state)
        print(json.dumps({"task": task["id"], "role": role, "decision": result["decision"], "artifact": artifact}, ensure_ascii=False), flush=True)
        if state["status"] == "blocked":
            return state
    state["status"] = "completed"
    state_save(root, state)
    return state


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    for name in ["status", "plan", "run", "pause", "resume", "next"]:
        subs.add_parser(name)
    probe = subs.add_parser("probe")
    probe.add_argument("role", choices=["developer", "reviewer"])
    probe.add_argument("--transport", choices=["app", "cli"], default="app")
    accept = subs.add_parser("accept")
    accept.add_argument("--request", required=True)
    accept.add_argument("--result", type=Path, required=True)
    approve = subs.add_parser("approve")
    approve.add_argument("--fingerprint", required=True)
    approve.add_argument("--by", required=True, choices=["sumire"])
    approve.add_argument("--confirm", required=True, choices=["approve-offline-batch"])
    recover = subs.add_parser("recover")
    recover.add_argument("--head", required=True)
    recover.add_argument("--confirm", required=True, choices=["inspected-and-retry"])
    args = parser.parse_args(argv)
    base = root / ".coordination"
    if args.command == "pause":
        (base / "pause").write_text(now(), encoding="utf-8")
        print("已请求暂停：当前轮结束并落盘后停止。")
        return 0
    if args.command in ["plan", "status"]:
        digest, manifest = fingerprint(root)
        value = {"fingerprint": digest, "scope": config(root)["scope"], "approval": "AWAITING_APPROVAL", "pause_requested": (base / "pause").exists()}
        try:
            approval_check(root)
            value["approval"] = "APPROVED"
        except Halt as exc:
            value["approval_detail"] = str(exc)
        if (base / "state.json").exists():
            value["state"] = read(base / "state.json")
        if args.command == "plan":
            value.update(config=config(root), frozen_manifest=manifest)
        print(json.dumps(value, ensure_ascii=False, indent=2))
        return 0
    with lock(base / "runner.lock"):
        if (base / "runtime/uncertain-process.json").exists():
            raise Halt("有未确认退出的进程，需先人工核对，禁止重复派发。")
        if args.command == "probe":
            if args.transport == "app":
                print(json.dumps(prepare_app(root, args.role), ensure_ascii=False, indent=2))
                return 0
            before = fingerprint(root)[0]
            result, artifact = invoke(root, args.role, "COMM", "communication-only", "sumire 已授权双对话通信测试。本轮只回显标识，decision=ACK，summary=通信成功，evidence=[]，issues=[]。不调用任何工具，不读写文件，不开始开发或评测，不向其他对话发消息。", timeout=120)
            if fingerprint(root)[0] != before:
                raise Halt("通信测试期间冻结文件变化。")
            print(json.dumps({"result": result, "artifact": artifact}, ensure_ascii=False, indent=2))
        elif args.command == "accept":
            print(json.dumps(accept_app(root, args.request, args.result), ensure_ascii=False, indent=2))
        elif args.command == "approve":
            if (base / "approval.json").exists():
                raise Halt("已有审批记录，禁止覆盖或用重新批准重置运行预算。下一批须单独审阅归档。")
            digest, manifest = fingerprint(root)
            if digest != args.fingerprint:
                raise Halt("指纹不匹配；请重新读取 plan。")
            if changes(root):
                raise Halt("批准前工作区必须干净。")
            if (base / "state.json").exists():
                raise Halt("已有运行记录，不能覆盖审批以重置预算；需另行审阅下一批配置。")
            write(base / "approval.json", {"approved_by": args.by, "approved_at": now(), "fingerprint": digest, "manifest": manifest, "base_commit": git(root, "rev-parse", "HEAD"), "scope": config(root)["scope"]})
            print("已记录审批；尚未启动。")
        elif args.command == "recover":
            approval_check(root)
            state = state_load(root)
            if state["status"] not in ["inflight", "blocked"]:
                raise Halt("当前不是需要恢复核对的状态。")
            if git(root, "rev-parse", "HEAD") != args.head or changes(root):
                raise Halt("HEAD 不匹配或工作区不干净；先检查并保存现场。")
            state.update(status="ready", head=args.head)
            state_save(root, state)
            print("已确认重试当前阶段；尚未启动，预算不重置。")
        else:
            if args.command == "resume":
                approval_check(root)
                (base / "pause").unlink(missing_ok=True)
            operation = prepare_app if config(root).get("transport") == "app" else run
            print(json.dumps(operation(root), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        raise SystemExit(main())
    except (Halt, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        raise SystemExit(2)
