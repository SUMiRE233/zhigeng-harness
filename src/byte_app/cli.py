"""Trusted local CLI, offline stub only; runtime files are not app auth."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from byte_core.sources import SourceStore, instant
from byte_core.history import HistoryStore
from .qa import QuestionAnswerApp, OfflineQAStub

ROOT = Path(__file__).resolve().parents[2]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Single-turn QA / original citation CLI — offline simulation")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "ask", "history", "open-citation", "revoke-source"):
        command = commands.add_parser(name)
        command.add_argument("--runtime", type=Path, required=True)
        command.add_argument("--now", required=True)
        if name == "init":
            command.add_argument("--sources", nargs="+", required=True)
        elif name == "revoke-source":
            command.add_argument("--source-id", required=True)
            command.add_argument("--namespace", default="fixture-v0.3")
            command.add_argument("--read-scopes", nargs="+", required=True)
        else:
            command.add_argument("--principal", required=True)
            command.add_argument("--read-scopes", nargs="*", default=[])
            if name == "ask":
                command.add_argument("--question", required=True)
                command.add_argument("--project", required=True)
                command.add_argument("--session", required=True)
                command.add_argument("--context-char-limit", type=int, default=200000)
                command.add_argument("--adapter", choices=("stub", "gateway"), default="stub")
                command.add_argument("--allow-real", action="store_true")
                command.add_argument("--env-file", type=Path, default=ROOT / ".env")
                command.add_argument("--model", default="gpt-6.1-sol")
                command.add_argument("--reasoning-effort", choices=("low", "medium", "high"), default="low")
                command.add_argument("--max-completion-tokens", type=int, default=1024)
                command.add_argument("--timeout", type=float, default=60)
                command.add_argument("--max-requests", type=int, default=6)
            else:
                command.add_argument("--record-id", required=True)
                if name == "open-citation": command.add_argument("--index", type=int, default=0)
    args = parser.parse_args(argv)
    runtime = args.runtime.resolve()
    try:
        if not runtime.is_relative_to((ROOT / ".coordination/runtime").resolve()):
            raise ValueError("use ignored runtime directory")
        clock = instant(args.now)
        if args.command == "init":
            docs = {d["id"]: d for d in json.loads((ROOT / "fixtures/knowledge-v0.3/source_documents.json").read_text(encoding="utf-8"))["documents"]}
            trusted = json.loads((ROOT / "fixtures/knowledge-v0.3/trusted_sources.json").read_text(encoding="utf-8"))["sources"]
            selected = []
            for id in args.sources:
                doc = deepcopy(docs[id])
                if instant(doc["published_at"]) > clock: raise ValueError("selected source not visible yet")
                selected.append({"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "document": doc,
                                 "read_scopes": [doc["project"]], "trusted_source": trusted[id], "ingested_at": doc["published_at"]})
            runtime.mkdir(parents=True, exist_ok=False)
            with SourceStore(runtime / "app.sqlite3") as sources:
                result = sources.publish_batch(selected)
                if result["status"] != "published": raise RuntimeError("initialization failed")
            value = {"status": "initialized", "simulation": True, "source_ids": args.sources}
        else:
            if not (runtime / "app.sqlite3").is_file(): raise ValueError("initialize runtime first")
            with SourceStore(runtime / "app.sqlite3") as sources:
                if args.command == "revoke-source":
                    # Explicit trusted operator action for this synthetic demo.
                    key = {"namespace": args.namespace, "upstream_source_id": args.source_id}
                    current = sources.read_current(key, current_read_scopes=args.read_scopes, now=args.now)
                    if current["status"] != "available":
                        value = {"status": "unavailable"}
                    else:
                        item = {"source_key": key, "document": current["document"], "trusted_source": current["trusted_source"], "read_scopes": [], "ingested_at": args.now}
                        value = {"status": sources.publish_batch([item])["status"]}
                else:
                    adapter = OfflineQAStub()
                    if args.command == "ask" and args.adapter == "gateway":
                        if not args.allow_real:
                            print(json.dumps({"status": "blocked", "reason": "explicit_allow_real_required", "model_calls": 0}))
                            return 2
                        from .gateway import GatewayAdapter
                        adapter = GatewayAdapter(env_file=args.env_file, model=args.model, reasoning_effort=args.reasoning_effort, max_completion_tokens=args.max_completion_tokens, timeout=args.timeout, max_requests=args.max_requests)
                    app = QuestionAnswerApp(sources, HistoryStore(sources), adapter, trace_dir=runtime / "traces", context_char_limit=getattr(args, "context_char_limit", 200000), allow_real=getattr(args, "allow_real", False))
                    identity = {"current_principal_id": args.principal, "current_read_scopes": args.read_scopes, "now": args.now}
                    if args.command == "ask":
                        value = app.ask(args.question, args.project, args.session, **identity)
                        # Actual adapter entry evidence, separate from the planned request trace.
                        (runtime / "traces" / (value["run_id"] + "-adapter-entry.json")).write_text(json.dumps(adapter.calls, ensure_ascii=False, indent=2), encoding="utf-8")
                    elif args.command == "history": value = app.read_history(args.record_id, **identity)
                    else: value = app.open_citation(args.record_id, args.index, **identity)
        print(json.dumps(value, ensure_ascii=False))
        return 0 if value["status"] in {"initialized", "saved", "available", "published"} else 2
    except Exception:
        print(json.dumps({"status": "failed", "reason": "local_cli_operation_failed"}))
        return 1


if __name__ == "__main__": raise SystemExit(main())
