"""Complete offline user path via real CLI subprocesses; no canned Gold output."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    runtime = args.output.resolve()
    if not runtime.is_relative_to((ROOT / ".coordination/runtime").resolve()) or runtime.exists():
        raise ValueError("new ignored runtime directory required")
    steps = []
    now = "2026-11-30T12:00:00+08:00"
    def cli(command, *extra):
        cmd = [sys.executable, "-B", "-X", "utf8", str(ROOT / "evaluation/app/run.py"), command, "--runtime", str(runtime), "--now", now, *extra]
        process = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        result = json.loads(process.stdout)
        steps.append({"command": command, "arguments": cmd[4:], "exit_code": process.returncode, "result": deepcopy(result), "stderr": process.stderr})
        if runtime.is_dir():
            (runtime / "cli-operations.json").write_text(json.dumps(steps, ensure_ascii=False, indent=2), encoding="utf-8")
        return process.returncode, result
    code, initialized = cli("init", "--sources", "COMMON", "A-INTRO", "B-INTRO")
    assert code == 0
    identity = ["--principal", "synthetic-ops", "--read-scopes", "A", "common"]
    code, answer = cli("ask", "--question", "上海家居客户能直接开始这个试点吗？请标出可核对依据。", "--project", "A", "--session", "synthetic-session", *identity)
    assert code == 0 and answer["status"] == "saved" and answer["simulation"] is True
    code, history = cli("history", "--record-id", answer["record_id"], *identity)
    assert code == 0 and history["answer"] == answer["answer"]
    code, citation = cli("open-citation", "--record-id", answer["record_id"], *identity)
    assert code == 0 and citation["reference"] == answer["citations"][0]
    assert cli("revoke-source", "--source-id", "A-INTRO", "--read-scopes", "A")[0] == 0
    assert cli("history", "--record-id", answer["record_id"], *identity)[1] == {"status": "unavailable"}
    assert cli("open-citation", "--record-id", answer["record_id"], *identity)[1] == {"status": "unavailable"}
    _, denied = cli("ask", "--question", "撤权后再次提问", "--project", "A", "--session", "synthetic-session", *identity)
    assert denied["status"] == "unavailable" and denied["model_calls"] == 0
    actual = json.loads((runtime / "traces" / (answer["run_id"] + "-adapter-entry.json")).read_text(encoding="utf-8"))
    assert len(actual) == answer["model_calls"] == 1
    assert json.loads(actual[0][1]["content"])["project"] == "A"
    summary = {"scope": "offline_qa_application_test", "cli_steps": len(steps), "first_ask_status": answer["status"],
               "first_ask_calls": len(actual), "history_status": history["status"], "citation_status": citation["status"],
               "after_revoke_status": denied["status"], "after_revoke_calls": denied["model_calls"], "simulation": answer["simulation"],
               "not_run": ["real_model_evaluation", "semantic_answer_quality", "C01-C05_business_acceptance", "UI"]}
    (runtime / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__": main()
