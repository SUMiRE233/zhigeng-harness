"""Trusted local synthetic operator CLI; configuration is not client auth."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3

from byte_core.sources import SourceStore
from byte_core.history import HistoryStore
from byte_core.pending import PendingStore
from byte_core.confirmation import ConfirmationIntake, LocalAuthorizationRegistry
from byte_core.publication import SyntheticPublication, LocalPublicationRegistry
from .qa import QuestionAnswerApp, OfflineQAStub
from .resume import ResumeApp, EvidenceStub

ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def application(runtime, config, adapter, allow_real=False):
    # Trusted operator-owned file, deliberately no --principal / role overrides.
    confirmation, publication = LocalAuthorizationRegistry(), LocalPublicationRegistry()
    for principal, grants in config["principals"].items():
        confirmation.set(principal, grants["confirmation"])
        publication.set(principal, grants["publication"])
    auth = {"principal_id": config["operator"], "authenticated": True}
    with SourceStore(runtime / "app.sqlite3") as sources:
        with sqlite3.connect(str(runtime / "app.sqlite3"), isolation_level=None) as writer:
            pending = PendingStore(sources)
            intake = ConfirmationIntake(pending, confirmation, writer)
            service = SyntheticPublication(sources, intake, publication)
            qa = QuestionAnswerApp(sources, HistoryStore(sources), adapter, trace_dir=runtime / "traces", allow_real=allow_real)
            yield ResumeApp(qa, pending, intake, service, confirmation), auth
        writer.close()


def main(argv=None, *, adapter_override=None):
    parser = argparse.ArgumentParser(description="Personal synthetic confirmation / publication / original-question new answer")
    parser.add_argument("command", choices=("ask", "history", "open-citation", "create", "status", "confirm", "publish", "resume", "result"))
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True, help="trusted local operator authorization JSON")
    parser.add_argument("--now", required=True)
    parser.add_argument("--record-id")
    parser.add_argument("--issue-id")
    parser.add_argument("--event-id")
    parser.add_argument("--command-id")
    parser.add_argument("--attempt-id")
    parser.add_argument("--input", type=Path, help="explicit event / publication command / gap JSON")
    parser.add_argument("--question")
    parser.add_argument("--project")
    parser.add_argument("--session")
    parser.add_argument("--index", type=int, default=0)
    parser.add_argument("--adapter", choices=("stub", "gateway"), default="stub")
    parser.add_argument("--allow-real", action="store_true")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    args = parser.parse_args(argv)
    try:
        runtime = args.runtime.resolve()
        if not runtime.is_relative_to((ROOT / ".coordination/runtime").resolve()) or not (runtime / "app.sqlite3").is_file():
            raise ValueError("initialized ignored runtime required")
        config = json.loads(args.config.read_text(encoding="utf8"))
        adapter = EvidenceStub()
        if args.command in {"ask", "resume"}:
            if args.adapter == "gateway":
                if not args.allow_real:
                    print(json.dumps({"status": "blocked", "model_calls": 0}))
                    return 2
                if adapter_override is None:
                    from .gateway import GatewayAdapter
                    adapter = GatewayAdapter(env_file=args.env_file, model="gpt-6.1-sol", reasoning_effort="low", max_completion_tokens=1024, timeout=60, max_requests=6)
            if adapter_override is not None: adapter = adapter_override
        with application(runtime, config, adapter, args.allow_real) as (app, auth):
            identity = app.identity(auth, args.now)
            if identity is None: value = {"status": "unavailable", "model_calls": 0}
            elif args.command == "ask": value = app.qa.ask(args.question, args.project, args.session, **identity)
            elif args.command == "history": value = app.qa.read_history(args.record_id, **identity)
            elif args.command == "open-citation": value = app.qa.open_citation(args.record_id, args.index, **identity)
            elif args.command == "create":
                data = json.loads(args.input.read_text(encoding="utf8"))
                value = app.create(args.record_id, args.issue_id, data["gap"], data["confirmation_scopes"], auth=auth, now=args.now)
            elif args.command == "status": value = app.status(args.issue_id, auth=auth, now=args.now)
            elif args.command == "confirm": value = app.confirm(json.loads(args.input.read_text(encoding="utf8")), auth=auth, now=args.now)
            elif args.command == "publish": value = app.publish(args.issue_id, json.loads(args.input.read_text(encoding="utf8")), auth=auth, now=args.now)
            elif args.command == "resume": value = app.resume(args.issue_id, args.event_id, args.command_id, args.attempt_id, auth=auth, now=args.now)
            else: value = app.read_attempt(args.attempt_id, auth=auth, now=args.now)
        print(json.dumps(value, ensure_ascii=False))
        return 0
    except Exception:
        print(json.dumps({"status": "incomplete", "reason": "local_operation_failed", "model_calls": "unknown"}))
        return 1


if __name__ == "__main__": raise SystemExit(main())
