"""Personal synthetic confirmation input receipt, not business approval.

Authentication and the local authorization registry are trusted server inputs.
An independent same-file writer serializes source writes while PendingStore uses
its own public read transaction. No source publication or resume is performed.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from datetime import timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from threading import RLock
from typing import Any, Iterator

from .pending import PendingStore
from .sources import encoded, instant, required, scope_list


class LocalAuthorizationRegistry:
    """Admin-controlled in-memory synthetic grants, not client credentials."""
    def __init__(self):
        self._records: dict[str, dict[str, Any]] = {}
        self._lock = RLock()

    def set(self, principal_id: str, record: dict[str, Any]) -> None:
        required(isinstance(principal_id, str) and bool(principal_id.strip()), "principal required")
        required(isinstance(record, dict) and set(record) == {"active", "read_scopes", "confirmation_scopes", "valid_from", "valid_to", "revision"}, "invalid authorization fields")
        value = deepcopy(record)
        required(type(value["active"]) is bool, "active must be boolean")
        value["read_scopes"] = scope_list(value["read_scopes"])
        value["confirmation_scopes"] = scope_list(value["confirmation_scopes"])
        start = instant(value["valid_from"])
        if value["valid_to"] is not None:
            required(instant(value["valid_to"]) > start, "invalid authorization interval")
        required(isinstance(value["revision"], str) and bool(value["revision"].strip()), "revision required")
        with self._lock:
            self._records[principal_id] = value

    def snapshot(self, principal_id: str) -> dict[str, Any] | None:
        with self._lock:
            return deepcopy(self._records.get(principal_id))


def event_value(event: Any) -> dict[str, str]:
    required(isinstance(event, dict) and set(event) == {"event_id", "issue_id", "statement", "occurred_at"}, "unknown or missing event fields")
    required(all(isinstance(v, str) and bool(v.strip()) for v in event.values()), "nonempty event fields required")
    instant(event["occurred_at"])
    return deepcopy(event)


def event_hash(event: dict[str, str], principal: str) -> str:
    value = deepcopy(event)
    value["occurred_at"] = instant(value["occurred_at"]).astimezone(timezone.utc).isoformat()
    return hashlib.sha256(encoded({"event": value, "principal_id": principal}).encode()).hexdigest()


class ConfirmationIntake:
    def __init__(self, pending_store: PendingStore, registry: LocalAuthorizationRegistry, write_connection: sqlite3.Connection):
        self.pending = pending_store
        self.registry = registry
        self.writer = write_connection
        self._verify_connections()
        self.writer.executescript("""
        CREATE TABLE IF NOT EXISTS confirmation_events (
            event_id TEXT PRIMARY KEY, principal_id TEXT NOT NULL, issue_id TEXT NOT NULL,
            event_hash TEXT NOT NULL, record_json TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS confirmation_no_update BEFORE UPDATE ON confirmation_events
            BEGIN SELECT RAISE(ABORT,'immutable input receipt'); END;
        CREATE TRIGGER IF NOT EXISTS confirmation_no_delete BEFORE DELETE ON confirmation_events
            BEGIN SELECT RAISE(ABORT,'immutable input receipt'); END;
        """)

    def _verify_connections(self) -> None:
        reader = self.pending.connection
        required(reader is not self.writer, "independent event connection required")
        if reader.in_transaction or self.writer.in_transaction:
            raise RuntimeError("intake requires both connections idle")
        def filename(connection):
            names = [r[2] for r in connection.execute("PRAGMA database_list") if r[1] == "main"]
            required(len(names) == 1 and bool(names[0]), "file-backed database required; memory databases unsupported")
            return Path(names[0]).resolve()
        read_file, write_file = filename(reader), filename(self.writer)
        required(read_file == write_file and read_file.samefile(write_file), "connections must use the same database file")

    @contextmanager
    def _locked(self) -> Iterator[None]:
        self._verify_connections()
        self.writer.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.writer.execute("COMMIT")
        except BaseException:
            if self.writer.in_transaction:
                self.writer.execute("ROLLBACK")
            # T07 also rolls back its own transaction on errors. Since it was idle
            # on entry, any remaining reader transaction belongs to this operation.
            if self.pending.connection.in_transaction:
                self.pending.connection.execute("ROLLBACK")
            raise

    def _authorization(self, auth_context: Any, now: str) -> tuple[str, dict[str, Any]] | None:
        clock = instant(now)
        auth = deepcopy(auth_context)
        if (not isinstance(auth, dict) or set(auth) != {"principal_id", "authenticated"}
                or auth["authenticated"] is not True or not isinstance(auth["principal_id"], str) or not auth["principal_id"].strip()):
            return None
        principal = auth["principal_id"]
        grant = self.registry.snapshot(principal)
        if grant is None or not grant["active"] or clock < instant(grant["valid_from"]) or (grant["valid_to"] is not None and clock >= instant(grant["valid_to"])):
            return None
        return principal, deepcopy(grant)

    def _issue(self, issue_id: str, principal: str, grant: dict[str, Any], now: str) -> dict[str, Any] | None:
        # Never query pending tables or substitute their owner for the actor.
        result = self.pending.read_pending(issue_id, current_principal_id=principal, current_read_scopes=deepcopy(grant["read_scopes"]), now=now)
        return result["record"] if result["status"] == "available" else None

    def _existing(self, event_id: str) -> tuple[str, dict[str, Any]] | None:
        row = self.writer.execute("SELECT event_hash,record_json FROM confirmation_events WHERE event_id=?", (event_id,)).fetchone()
        return (row[0], json.loads(row[1])) if row else None

    def _original_visible(self, record: dict[str, Any], principal: str, grant: dict[str, Any], now: str) -> bool:
        return (record["principal_id"] == principal and instant(record["received_at"]) <= instant(now)
                and self._issue(record["event"]["issue_id"], principal, grant, now) is not None)

    def submit(self, event: dict[str, str], *, auth_context: dict[str, Any], now: str) -> dict[str, str]:
        value = event_value(event)
        auth = self._authorization(auth_context, now)
        if auth is None:
            return {"status": "unavailable"}
        principal, grant = auth
        with self._locked():
            existing = self._existing(value["event_id"])
            if existing and not self._original_visible(existing[1], principal, grant, now):
                return {"status": "unavailable"}
            issue = self._issue(value["issue_id"], principal, grant, now)
            if issue is None or not set(issue["required_confirmation_scopes"]).issubset(grant["confirmation_scopes"]):
                return {"status": "unavailable"}
            required(instant(issue["created_at"]) <= instant(value["occurred_at"]) <= instant(now), "event time outside issue creation and now")
            digest = event_hash(value, principal)
            if existing:
                return {"status": "unchanged" if existing[0] == digest else "conflict"}
            record = {"event": value, "principal_id": principal, "received_at": now,
                      "authorization_revision": grant["revision"], "checked_confirmation_scopes": deepcopy(issue["required_confirmation_scopes"]),
                      "issue_binding": {"issue_id": issue["issue_id"], "owner_id": issue["owner_id"], "created_at": issue["created_at"]}}
            self.writer.execute("INSERT INTO confirmation_events VALUES (?,?,?,?,?)", (value["event_id"], principal, value["issue_id"], digest, encoded(record)))
            return {"status": "input_recorded"}

    def read_event(self, event_id: str, *, auth_context: dict[str, Any], now: str) -> dict[str, Any]:
        auth = self._authorization(auth_context, now)
        if auth is None:
            return {"status": "unavailable"}
        principal, grant = auth
        with self._locked():
            existing = self._existing(event_id)
            if existing is None or not self._original_visible(existing[1], principal, grant, now):
                return {"status": "unavailable"}
            return {"status": "available", "state": "input_recorded", "meaning": "historical_receipt_not_current_approval_or_issue_resolution", "record": deepcopy(existing[1])}
