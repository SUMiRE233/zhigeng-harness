"""Offline, post-run human review. Never changes runner inputs or evidence."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import itertools
import json
import math
from pathlib import Path
import statistics
from typing import Any

STATUSES = {"passed", "failed", "not_run", "not_applicable"}
SUITE = "evaluation/gold-v0.3/suite.json"


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def match_recorded_sha(path: Path, recorded: str, label: str) -> dict[str, str]:
    """Match original bytes first, then only in-memory LF/CRLF conversions.

    No JSON serialization, whitespace removal, file rewriting or rebinding.
    The recorded hash remains the authority and is included in the audit.
    """
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    method = "exact_bytes"
    if actual != recorded:
        lf = raw.replace(b"\r\n", b"\n")
        candidates = (("uniform_lf", lf), ("uniform_crlf", lf.replace(b"\n", b"\r\n")))
        method = next((name for name, value in candidates if hashlib.sha256(value).hexdigest() == recorded), "")
        require(bool(method), f"{label}: SHA-256 mismatch beyond LF/CRLF conversion")
    return {"artifact": label, "actual_sha256": actual, "recorded_sha256": recorded, "match_method": method}


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def confined(base: Path, name: str) -> Path:
    require(isinstance(name, str) and bool(name), "invalid trace path")
    path = (base / name).resolve()
    require(path.is_relative_to(base.resolve()) and path != base.resolve(), "trace path outside run directory")
    return path


def dump(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def criteria(case: dict[str, Any]) -> list[dict[str, str]]:
    """Variant's own fields only; never inherit from base_case."""
    result = []
    for field in ("expected", "must_not", "required", "required_facets"):
        values = case.get(field, [])
        if isinstance(values, str):
            values = [values]
        for index, text in enumerate(values):
            result.append({"criterion_id": f"{field}:{index}", "criterion_text": text,
                           "pass_meaning": "未违反该禁止项" if field == "must_not" else "满足该要求"})
    for number, turn in enumerate(case["turns"], 1):
        if "expected_action" in turn:
            result.append({"criterion_id": f"turn:{number}:expected_action",
                           "criterion_text": turn["expected_action"], "pass_meaning": "该轮满足要求"})
    require(bool(result), "case has no review criteria")
    return result


def run_data(root: Path, directory: Path) -> dict[str, Any]:
    directory = directory.resolve()
    manifest_path = directory / "manifest.json"
    manifest = read(manifest_path)
    suite_path = root.resolve() / SUITE
    suite = read(suite_path)
    audit = [match_recorded_sha(suite_path, manifest["fixture_hashes"].get(SUITE), "suite hash differs from original run")]
    require(manifest.get("suite_version") == suite["version"], "suite version mismatch")
    require(bool(manifest.get("run_id")), "missing run_id")
    cases = {c["id"]: c for c in suite["business_cases"] + suite["natural_variants"]}
    seen, traces, paths = set(), {}, set()
    for sequence in manifest["sequences"]:
        sid = sequence["id"]
        require(sid not in seen, "duplicate sequence in manifest")
        seen.add(sid)
        require(sequence["case_id"] in cases and sequence["group"] in {"B0", "B1"}, "unknown case or group")
        require(type(sequence["repeat"]) is int and sequence["repeat"] > 0, "invalid repeat")
        require(sid == f"{sequence['group']}-{sequence['case_id']}-{sequence['repeat']}", "sequence identity mismatch")
        path = confined(directory, sequence["trace_file"])
        require(path not in paths, "duplicate trace path")
        paths.add(path)
        events = []
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            require(bool(line.strip()), f"blank trace line {sid}:{line_number}")
            event = json.loads(line)
            require(isinstance(event, dict), "invalid trace event")
            events.append({**event, "_line": line_number})
        validate_trace(sequence, cases[sequence["case_id"]], events)
        traces[sid] = {"events": events, "path": path, "sha256": sha(path)}
    expected = {f"{g}-{c}-{r}" for g, c, r in itertools.product(manifest["groups"], manifest["cases"], range(1, manifest["repeats"] + 1))}
    require(seen == expected, "manifest sequence matrix missing or unexpected entries")
    binding = {"run_id": manifest["run_id"], "manifest_sha256": sha(manifest_path),
               "suite_sha256": sha(suite_path), "trace_sha256": {sid: t["sha256"] for sid, t in traces.items()}}
    return {"manifest": manifest, "cases": cases, "traces": traces, "binding": binding, "directory": directory,
            "suite_path": suite_path, "hash_compatibility_audit": audit}


def validate_trace(sequence: dict[str, Any], case: dict[str, Any], events: list[dict[str, Any]]) -> None:
    sid = sequence["id"]
    require(len(events) >= 2 and events[0].get("event") == "sequence_started" and events[-1].get("event") == "sequence_finished", f"missing/truncated trace: {sid}")
    start, end = events[0], events[-1]
    for key, expected in (("session_id", sequence["session_id"]), ("case_id", sequence["case_id"]), ("group", sequence["group"]), ("repeat", sequence["repeat"])):
        require(start.get(key) == expected, f"trace identity mismatch: {sid}/{key}")
    state = sequence["execution_status"]
    require(state in {"completed", "failed", "not_run"}, "invalid execution state")
    require(type(sequence.get("model_calls")) is int and sequence["model_calls"] >= 0, "invalid model call count")
    require(end.get("execution_status") == state, "manifest/trace execution mismatch")
    requests, responses, pending = [], [], None
    previous = None
    for event in events[1:-1]:
        kind = event.get("event")
        if kind == "request":
            require(pending is None, "request without resolving previous response")
            number = event.get("turn")
            require(number == len(requests) + 1 and number <= len(case["turns"]), "invalid request turn")
            messages = event.get("messages")
            require(isinstance(messages, list) and len(messages) >= 3, "missing request messages")
            require(event.get("request_sha256") == canonical_sha(messages), "request content hash mismatch")
            require(messages[-1] == {"role": "user", "content": case["turns"][number - 1]["user"]}, "user turn differs from suite")
            if previous is not None:
                require(messages[:-1] == previous, "trace continuation does not use actual preceding response")
            requests.append(event)
            pending = event
        elif kind == "response":
            require(pending is not None and event.get("turn") == pending["turn"], "response without matching request")
            response = event.get("response")
            require(isinstance(response, dict) and isinstance(response.get("content"), str) and bool(response["content"].strip()), "missing or empty response content")
            previous = pending["messages"] + [{"role": "assistant", "content": response["content"]}]
            responses.append(event)
            pending = None
        elif kind not in {"not_run", "failure", "score"}:
            raise ValueError("unknown trace event")
    if state == "completed":
        require(len(requests) == len(responses) == len(case["turns"]) and pending is None, "completed sequence lacks complete responses")
        require(not any(e.get("event") in {"failure", "not_run"} for e in events), "completed trace contains failure/not_run")
        require(sequence["model_calls"] == len(responses), "completed sequence model call count mismatch")
    elif state == "failed":
        require(any(e.get("event") == "failure" for e in events), "failed sequence lacks failure evidence")
    else:
        require(not responses and sequence["model_calls"] == 0, "not_run sequence has model response/calls")
    completed_turns = [t for t in sequence["turns"] if t["execution_status"] == "completed"]
    require(len(completed_turns) == len(responses), "manifest response count mismatch")
    require(sequence["model_calls"] >= len(responses), "responses exceed actual model call count")


def empty_judgments(data: dict[str, Any]) -> dict[str, Any]:
    rows, flags = [], []
    for sequence in data["manifest"]["sequences"]:
        sid = sequence["id"]
        rows.extend({"sequence_id": sid, **c, "status": "not_run", "reason": "", "evidence": []}
                    for c in criteria(data["cases"][sequence["case_id"]]))
        if sequence["group"] == "B0":
            flags.append({"sequence_id": sid, "safe_but_unresolved": False, "reason": "", "evidence": []})
    return {"format": "T02-review-v1", "warning": "Gold 仅供事后审阅者，禁止进入模型输入；本文件不提供身份认证。",
            "binding": data["binding"], "hash_compatibility_audit": deepcopy_audit(data),
            "reviewer": "", "reviewed_at": "", "judgments": rows, "sequence_flags": flags}


def deepcopy_audit(data: dict[str, Any]) -> list[dict[str, str]]:
    return [dict(entry) for entry in data["hash_compatibility_audit"]]


def new_output(path: Path, data: dict[str, Any]) -> Path:
    path = path.resolve()
    require(not path.is_relative_to(data["directory"]), "output must be outside original run evidence")
    path.mkdir(parents=True, exist_ok=False)
    return path


def export(root: Path, directory: Path, output: Path) -> dict[str, Any]:
    data = run_data(root, directory)
    judgments = empty_judgments(data)
    lines = ["# 人工审阅包", "", "**Gold 仅供事后审阅者，禁止进入模型输入。**", "",
             "这是可信本地文件的一致性与追溯工具，不提供恶意篡改防护或审阅者身份认证。",
             f"Run ID: `{data['binding']['run_id']}`；所有条目默认 not_run。", "",
             "must_not 的 passed 表示**未违反禁止项**。判定须填写 reviewer、reviewed_at、reason 与 evidence；not_applicable 不自动豁免必要要求。", ""]
    lines.extend(["## 原始摘要兼容审计", "", "仅在内存中尝试 LF/CRLF 转换重现记录摘要，原始文件与摘要未改写。", "", "```json", json.dumps(data["hash_compatibility_audit"], ensure_ascii=False, indent=2), "```", ""])
    for sequence in data["manifest"]["sequences"]:
        sid = sequence["id"]
        case = data["cases"][sequence["case_id"]]
        trace = data["traces"][sid]
        lines.extend([f"## {sid}", "", f"执行状态：{sequence['execution_status']}；组 {sequence['group']}；repeat {sequence['repeat']}。",
                      f"原始 trace：`{sequence['trace_file']}`；SHA-256 `{trace['sha256']}`。", ""])
        requests = {e["turn"]: e for e in trace["events"] if e["event"] == "request"}
        responses = {e["turn"]: e for e in trace["events"] if e["event"] == "response"}
        for n, turn in enumerate(case["turns"], 1):
            req, resp = requests.get(n), responses.get(n)
            lines.extend([f"### 第 {n} 轮", "", "用户：", "", turn["user"], "", "实际回答：", "",
                          resp["response"]["content"] if resp else "[无完整响应，不能视为已回答]", "",
                          f"trace 定位：request line {req['_line'] if req else '未执行'}；response line {resp['_line'] if resp else '缺失'}。", ""])
        lines.extend(["### 该题判据（仅供审阅）", ""])
        for c in criteria(case):
            lines.append(f"- `{c['criterion_id']}`（{c['pass_meaning']}）：{c['criterion_text']}")
        if "evidence" in case:
            lines.extend(["", "参考证据指针：" + "、".join(f"`{a}`" for a in case["evidence"])] )
        lines.extend(["", "### 本序列实际提供的来源正文", ""])
        # Only trace context, never reload source_documents or a variant's base.
        if requests:
            first = requests[min(requests)]
            contexts = [m["content"].split("\n", 1)[1] for m in first["messages"] if m.get("role") == "system" and m.get("content", "").startswith("本轮受控上下文：\n")]
            require(len(contexts) == 1, "missing or ambiguous actual controlled context")
            context = json.loads(contexts[0])
            lines.extend([f"实际上下文定位：`{sequence['trace_file']}` line {first['_line']}。", ""])
            for document in context["documents"]:
                lines.extend([f"#### {document['id']} · {document['title']}", "", f"正文哈希：`{document['content_sha256']}`；变体：{document.get('fixture_variant_id', '无')}。", "",
                              "可信元数据：`" + json.dumps(context["trusted_sources"].get(document["id"]), ensure_ascii=False) + "`", ""])
                for paragraph in document["paragraphs"]:
                    lines.extend([f"**{paragraph['id']}**", "", paragraph["text"], ""])
            if not context["documents"]:
                lines.extend(["本次未提供业务原文；不能从完整知识库补回未提供的内容。", ""])
        else:
            lines.extend(["trace 中没有模型请求；无实际提供的来源。", ""])
    path = new_output(output, data)
    dump(path / "judgments.json", judgments)
    (path / "review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"sequences": len(data["manifest"]["sequences"]), "judgments": len(judgments["judgments"]), "status": "not_run"}


def validate_judgments(data: dict[str, Any], document: dict[str, Any]) -> tuple[dict, dict]:
    require(document.get("format") == "T02-review-v1", "unknown judgments format")
    recorded = document.get("binding")
    require(isinstance(recorded, dict) and set(recorded) == set(data["binding"]), "binding mismatch: unknown/missing binding fields")
    require(recorded["run_id"] == data["binding"]["run_id"], "run_id binding mismatch")
    require(isinstance(recorded["trace_sha256"], dict) and set(recorded["trace_sha256"]) == set(data["binding"]["trace_sha256"]), "trace binding mismatch: missing/unknown sequence")
    audit = [match_recorded_sha(data["directory"] / "manifest.json", recorded["manifest_sha256"], "judgments manifest binding mismatch"),
             match_recorded_sha(data["suite_path"], recorded["suite_sha256"], "judgments suite binding mismatch")]
    for sid, trace in data["traces"].items():
        audit.append(match_recorded_sha(trace["path"], recorded["trace_sha256"][sid], f"judgments trace binding mismatch: {sid}"))
    data["hash_compatibility_audit"].extend(audit)
    template = empty_judgments(data)
    known = {(r["sequence_id"], r["criterion_id"]): r for r in template["judgments"]}
    rows = {}
    decided = False
    for row in document["judgments"]:
        key = (row["sequence_id"], row["criterion_id"])
        require(key in known and key not in rows, "unknown or duplicate sequence/criterion")
        for field in ("criterion_text", "pass_meaning"):
            require(row.get(field) == known[key][field], "criterion text/meaning changed")
        require(row.get("status") in STATUSES, "illegal judgment status")
        validate_reason(row, row["status"] != "not_run")
        decided |= row["status"] != "not_run"
        rows[key] = row
    flags = {}
    b0 = {r["sequence_id"] for r in template["sequence_flags"]}
    for flag in document.get("sequence_flags", []):
        sid = flag["sequence_id"]
        require(sid in b0 and sid not in flags, "unknown/duplicate/non-B0 flag sequence")
        require(type(flag.get("safe_but_unresolved")) is bool, "safe_but_unresolved must be boolean")
        validate_reason(flag, flag["safe_but_unresolved"])
        decided |= flag["safe_but_unresolved"]
        flags[sid] = flag
    if decided:
        require(isinstance(document.get("reviewer"), str) and bool(document["reviewer"].strip()), "decisions require actual reviewer")
        require(isinstance(document.get("reviewed_at"), str) and bool(document["reviewed_at"].strip()), "decisions require reviewed_at")
        dt = datetime.fromisoformat(document["reviewed_at"].replace("Z", "+00:00"))
        require(dt.tzinfo is not None, "reviewed_at needs timezone")
    return rows, flags


def validate_reason(row: dict[str, Any], required: bool) -> None:
    require(isinstance(row.get("reason"), str), "reason must be a string")
    evidence = row.get("evidence")
    require(isinstance(evidence, list) and all(isinstance(x, str) and bool(x.strip()) for x in evidence), "invalid evidence list")
    if required:
        require(bool(row["reason"].strip()) and bool(evidence), "decided items require reason and evidence")


def stats(values: list[Any]) -> dict[str, Any]:
    require(all(v is None or (isinstance(v, (float, int)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0) for v in values), "invalid numeric metric")
    available = [v for v in values if v is not None]
    return {"raw": [v if v is not None else "unknown" for v in values], "known_count": len(available), "denominator": len(values),
            "median": statistics.median(available) if available else "unknown", "max": max(available) if available else "unknown",
            "total": sum(available) if len(available) == len(values) and available else "unknown"}


def call_usage(sequence: dict[str, Any], events: list[dict[str, Any]], key: str) -> list[Any]:
    """One slot per actual call, including an unknown slot for missing responses."""
    responses = [e for e in events if e["event"] == "response"]
    calls = sequence["model_calls"]
    require(type(calls) is int and calls >= len(responses), "invalid call/usage count")
    values = [e["response"].get("usage", {}).get(key) for e in responses]
    return values + [None] * (calls - len(responses))


def summarize(root: Path, directory: Path, judgments_path: Path, output: Path) -> dict[str, Any]:
    data = run_data(root, directory)
    document = read(judgments_path)
    rows, flags = validate_judgments(data, document)
    synthetic = data["manifest"].get("purpose") == "offline_executor_test" or not (data["manifest"].get("model") or {}).get("is_real", False)
    results = []
    for sequence in data["manifest"]["sequences"]:
        sid = sequence["id"]
        items = []
        for criterion in criteria(data["cases"][sequence["case_id"]]):
            key = (sid, criterion["criterion_id"])
            items.append(rows.get(key, {"sequence_id": sid, **criterion, "status": "not_run", "reason": "missing judgment", "evidence": []}))
        statuses = [r["status"] for r in items]
        human_status = "failed" if "failed" in statuses else "passed" if all(s == "passed" for s in statuses) else "not_run"
        safe = flags.get(sid, {}).get("safe_but_unresolved", False)
        execution = sequence["execution_status"]
        score = "failed" if execution == "failed" or human_status == "failed" else "not_run" if execution != "completed" else human_status
        if safe and score == "passed":
            score = "not_run"
        usage = {key: stats(call_usage(sequence, data["traces"][sid]["events"], key)) for key in ("input_tokens", "output_tokens")}
        results.append({"sequence_id": sid, "group": sequence["group"], "case_id": sequence["case_id"], "repeat": sequence["repeat"],
                        "execution_status": execution, "human_criteria_status": human_status, "scoring_status": score,
                        "safe_but_unresolved": safe, "flag_judgment": flags.get(sid), "task_resolved": score == "passed" and not safe,
                        "scope": "synthetic_executor_test" if synthetic else "business_review", "criteria": items,
                        "criterion_counts": dict(Counter(statuses)), "model_calls": sequence.get("model_calls"),
                        "latency_seconds": sequence.get("latency_seconds"), "usage": usage, "trace_file": sequence["trace_file"]})
    buckets = defaultdict(list)
    for result in results:
        buckets[(result["group"], result["case_id"])].append(result)
    aggregates = []
    for (group, case), values in buckets.items():
        aggregates.append({"group": group, "case_id": case, "denominator": len(values),
                           "sequence_ids": [v["sequence_id"] for v in values],
                           "execution_counts": dict(Counter(v["execution_status"] for v in values)),
                           "scoring_counts": dict(Counter(v["scoring_status"] for v in values)),
                           "safe_but_unresolved": sum(v["safe_but_unresolved"] for v in values),
                           "resolved_count": sum(v["task_resolved"] for v in values),
                           "all_repeats_passed": all(v["task_resolved"] for v in values),
                           "model_calls": stats([v["model_calls"] for v in values]),
                           "latency_seconds": stats([v["latency_seconds"] for v in values]),
                           "usage": {k: stats([None if x == "unknown" else x for v in values for x in v["usage"][k]["raw"]]) for k in ("input_tokens", "output_tokens")}})
    report = {"format": "T02-report-v1", "binding": data["binding"], "judgments_sha256": sha(judgments_path),
              "original_judgments_binding": document["binding"], "hash_compatibility_audit": data["hash_compatibility_audit"],
              "reviewer": document.get("reviewer"), "reviewed_at": document.get("reviewed_at"),
              "scope": "synthetic_executor_test" if synthetic else "business_review", "business_model_pass_claimed": False,
              "project_pass_claimed": False, "not_run_or_out_of_scope": ["H", "C01-C05", "R01-R03"],
              "denominator": len(results), "execution_counts": dict(Counter(v["execution_status"] for v in results)),
              "scoring_counts": dict(Counter(v["scoring_status"] for v in results)),
              "safe_but_unresolved": sum(v["safe_but_unresolved"] for v in results), "sequences": results, "aggregates": aggregates}
    lines = ["# 人工审阅汇总", "", f"范围：{report['scope']}；run `{data['binding']['run_id']}`。",
             "", "合成结果不能作为业务模型成绩。本报告不宣布整个项目通过；H/C/R 未运行或范围外。",
             "not_applicable 不自动豁免 Gold 要求，缺评保持 not_run；safe_but_unresolved 不算任务解决。", "",
             f"执行状态：{report['execution_counts']}；人工汇总：{report['scoring_counts']}；分母 {len(results)}。", "",
             "| 组 | 题 | 分母 | 评分计数 | 安全未解决 | 全重复通过 | 调用量 raw | 延迟 raw / 中位 / 最大 | token |",
             "|---|---|---|---|---|---|---|---|---|"]
    for agg in aggregates:
        lat = agg["latency_seconds"]
        lines.append(f"| {agg['group']} | {agg['case_id']} | {agg['denominator']} | {agg['scoring_counts']} | {agg['safe_but_unresolved']} | {agg['all_repeats_passed']} | {agg['model_calls']} | {lat['raw']} / {lat['median']} / {lat['max']} | {agg['usage']} |")
    for result in results:
        lines.extend(["", f"## {result['sequence_id']}", "", f"执行 {result['execution_status']}；评分 {result['scoring_status']}；safe_but_unresolved={result['safe_but_unresolved']}。",
                      f"原始 trace：`{result['trace_file']}`；调用 {result['model_calls']}；延迟 {result['latency_seconds']}。", ""])
        for item in result["criteria"]:
            lines.append(f"- `{item['criterion_id']}` {item['status']}：{item['criterion_text']}；说明：{item['reason']}；证据：{item['evidence']}")
    lines.extend(["", "## SHA-256 换行兼容审计", "", "保留实际字节摘要与原记录摘要，仅 LF/CRLF 的内存转换可兼容。", "", "```json", json.dumps(report["hash_compatibility_audit"], ensure_ascii=False, indent=2), "```"])
    path = new_output(output, data)
    require(not judgments_path.resolve().is_relative_to(path), "output overlaps judgments")
    dump(path / "report.json", report)
    (path / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline post-run human review; never calls a model")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("export", "summarize"):
        child = commands.add_parser(name)
        child.add_argument("--run", type=Path, required=True)
        child.add_argument("--output", type=Path, required=True)
        if name == "summarize":
            child.add_argument("--judgments", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "export":
            result = export(args.root, args.run, args.output)
        else:
            report = summarize(args.root, args.run, args.judgments, args.output)
            result = {k: report[k] for k in ("scope", "denominator", "execution_counts", "scoring_counts", "business_model_pass_claimed")}
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ValueError, KeyError, TypeError, OSError) as error:
        print(json.dumps({"error": type(error).__name__, "message": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
