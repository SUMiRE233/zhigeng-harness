"""Real stdin, separate processes; personal synthetic positive example only."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_app.workbench import Index, now
from byte_app.resume import EvidenceStub
from byte_app.resume_cli import application


def drive(workspace=None, *, mode="stub", allow_real=False):
    workspace = workspace or ("demo-" + uuid4().hex[:12])
    # Keep the driver from creating a path the actual entry would reject.
    import re
    if not re.fullmatch(r"[\w-]{1,64}", workspace): raise ValueError("invalid workspace")
    if mode == "gateway" and not allow_real: raise ValueError("explicit allow-real required")
    runtime = ROOT / ".coordination/runtime/workbench" / workspace
    runtime.mkdir(parents=True, exist_ok=False)
    initial = runtime / "initial.txt"
    initial.write_text("【本人合成演示】我的本地演示参数‘窗口分钟数’尚未设定。没有默认值，不能猜测，等待我本人明确设定；不涉及任何真实组织的批准。", encoding="utf8")
    supplement = runtime / "supplement.txt"
    supplement.write_text("【本人明确的合成设定】在我个人的本地合成演示场景内，窗口分钟数现在设定为17分钟，适用于本次演示；这项明确设定补充初始资料中的未设定状态。不是对真实组织流程或客户业务的批准，不应用于其他场景。", encoding="utf8")
    phases = [
        ["1", "本人合成初始说明", str(initial), "导入", "2", "在本人合成场景内，窗口分钟数是多少？", "3", "1", "1", "4", "1", "我尚未明确设定窗口分钟数，需要本人输入。", "0"],
        ["5", "1", "我本人明确把本合成演示的窗口分钟数设为17分钟，不是组织批准。", "6", "1", "本人合成参数设定", str(supplement), "发布", "7", "1", "8", "1", "7", "1", "0"],
        ["8", "1", "0"],
    ]
    records = []
    command = [sys.executable, "-B", "-X", "utf8", str(ROOT / "evaluation/app/workbench.py"), "--workspace", workspace, "--adapter", mode]
    if allow_real: command.append("--allow-real")
    for number, phase in enumerate(phases, 1):
        stdin = "\n".join(phase) + "\n"
        (runtime / f"phase-{number}.stdin.txt").write_text(stdin, encoding="utf8")
        result = subprocess.run(command, input=stdin, capture_output=True, text=True, encoding="utf8", cwd=ROOT, timeout=150)
        (runtime / f"phase-{number}.stdout.txt").write_text(result.stdout, encoding="utf8")
        (runtime / f"phase-{number}.stderr.txt").write_text(result.stderr, encoding="utf8")
        records.append({"phase": number, "command": command, "exit_code": result.returncode, "stdin": f"phase-{number}.stdin.txt", "stdout": f"phase-{number}.stdout.txt", "stderr": f"phase-{number}.stderr.txt"})
        (runtime / "processes.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf8")
        if result.returncode: break
    index = Index(runtime)
    try:
        issue = index.db.execute("SELECT * FROM issues ORDER BY rowid LIMIT 1").fetchone()
        count = index.count(mode)
        value = {"status": "unavailable"}
        if issue and issue["attempt_id"]:
            config = json.loads((runtime / "operator.json").read_text(encoding="utf8"))
            with application(runtime, config, EvidenceStub()) as (app, auth):
                value = app.read_attempt(issue["attempt_id"], auth=auth, now=now())
        text = value.get("answer", {}).get("answer", "")
        report = {"workspace": workspace, "simulation": mode == "stub", "process_count": len(records), "exit_codes": [r["exit_code"] for r in records],
                  "conservative_call_reservations": count, "resume_status": value["status"],
                  "new_record_id": value.get("answer", {}).get("record_id"), "original_record_id": value.get("original_record_id"),
                  "numeric_17_mention_only_not_semantic_acceptance": "17" in text,
                  "passed": len(records) == 3 and all(r["exit_code"] == 0 for r in records) and value["status"] == "completed" and count == 2,
                  "meaning": "personal_synthetic_workflow_not_organization_approval_or_business_resolution"}
        (runtime / "driver-summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
        return report
    finally: index.db.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="跨进程 stdin 操作同一工作台，默认仅模拟")
    parser.add_argument("--workspace")
    parser.add_argument("--adapter", choices=("stub", "gateway"), default="stub")
    parser.add_argument("--allow-real", action="store_true")
    args = parser.parse_args(argv)
    if args.adapter == "gateway" and not args.allow_real:
        print("未显式允许真实模式，零网络请求。")
        return 2
    report = drive(args.workspace, mode=args.adapter, allow_real=args.allow_real)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__": raise SystemExit(main())
