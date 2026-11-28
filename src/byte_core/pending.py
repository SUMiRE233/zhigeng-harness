"""Immutable personal pending issues; no confirmation, publication or resume."""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from datetime import timezone
import hashlib
import json
from typing import Any, Iterator

from .sources import SourceStore, encoded, instant, required, scope_list, source_key


FIELDS = {"issue_id", "owner_id", "question", "gap", "required_confirmation_scopes",
          "required_read_scopes", "evidence_refs", "created_at"}


def normalize(record: Any) -> dict[str, Any]:
    required(isinstance(record, dict) and set(record) == FIELDS, "unknown or missing pending issue fields")
    value = deepcopy(record)
    for field in ("issue_id", "owner_id", "question", "gap"):
        required(isinstance(value[field], str) and bool(value[field].strip()), "nonempty issue identifiers and text required")
    for field in ("required_confirmation_scopes", "required_read_scopes"):
        value[field] = scope_list(value[field])
        required(bool(value[field]), "nonempty issue scopes required")
    refs = value["evidence_refs"]
    required(isinstance(refs, list) and bool(refs), "nonempty evidence references required")
    unique = {}
    for ref in refs:
        required(isinstance(ref, dict) and set(ref) == {"source_key", "version_id", "paragraph_id"}, "invalid evidence fields")
        source_key(ref["source_key"])
        required(all(isinstance(ref[k], str) and bool(ref[k].strip()) for k in ("version_id", "paragraph_id")), "invalid evidence identifiers")
        unique[encoded(ref)] = deepcopy(ref)
    value["evidence_refs"] = [unique[key] for key in sorted(unique)]
    instant(value["created_at"])
    return value


def state_hash(value: dict[str, Any]) -> str:
    canonical = deepcopy(value)
    canonical["created_at"] = instant(canonical["created_at"]).astimezone(timezone.utc).isoformat()
    return hashlib.sha256(encoded(canonical).encode("utf-8")).hexdigest()


class PendingStore:
    def __init__(self, source_store: SourceStore):
        self.sources = source_store
        self.connection = source_store.connection
        if self.connection.in_transaction:
            raise RuntimeError("pending initialization requires an idle connection")
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS pending_issues (
            issue_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
            state_hash TEXT NOT NULL, record_json TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS pending_no_update BEFORE UPDATE ON pending_issues
            BEGIN SELECT RAISE(ABORT,'immutable pending issue'); END;
        CREATE TRIGGER IF NOT EXISTS pending_no_delete BEFORE DELETE ON pending_issues
            BEGIN SELECT RAISE(ABORT,'immutable pending issue'); END;
        """)

    @contextmanager
    def _transaction(self, *, write: bool = False) -> Iterator[None]:
        if self.connection.in_transaction:
            raise RuntimeError("pending calls require an idle shared connection")
        self.connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield
            self.connection.execute("COMMIT")
        except BaseException:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    @staticmethod
    def _identity(principal: Any, scopes: Any) -> bool:
        return (isinstance(principal, str) and bool(principal.strip()) and isinstance(scopes, list)
                and bool(scopes) and all(isinstance(s, str) and bool(s.strip()) for s in scopes))

    def _authorized(self, value: dict[str, Any], principal: str, scopes: list[str], now: str) -> list[dict[str, Any]] | None:
        if value["owner_id"] != principal or instant(value["created_at"]) > instant(now) or not set(value["required_read_scopes"]).issubset(scopes):
            return None
        evidence = []
        for ref in value["evidence_refs"]:
            result = self.sources.read_paragraph(ref["source_key"], ref["version_id"], ref["paragraph_id"], current_read_scopes=scopes, now=now)
            if result["status"] != "available":
                return None
            evidence.append(result)
        return evidence

    def create_pending(self, record: dict[str, Any], *, current_principal_id: str | None,
                       current_read_scopes: list[str] | None, now: str) -> dict[str, str]:
        value = normalize(record)
        clock = instant(now)
        required(instant(value["created_at"]) <= clock, "created_at cannot be after now")
        principal, scopes = deepcopy((current_principal_id, current_read_scopes))
        if not self._identity(principal, scopes) or value["owner_id"] != principal:
            return {"status": "unavailable"}
        with self._transaction(write=True):
            existing = self.connection.execute("SELECT * FROM pending_issues WHERE issue_id=?", (value["issue_id"],)).fetchone()
            if existing is not None and self._authorized(json.loads(existing["record_json"]), principal, scopes, now) is None:
                return {"status": "unavailable"}
            evidence = self._authorized(value, principal, scopes, now)
            if evidence is None:
                return {"status": "unavailable"}
            for source in evidence:
                required(instant(value["created_at"]) >= max(instant(source["published_at"]), instant(source["ingested_at"])), "created_at precedes evidence visibility")
            digest = state_hash(value)
            if existing is not None:
                return {"status": "unchanged" if existing["state_hash"] == digest else "conflict"}
            self.connection.execute("INSERT INTO pending_issues VALUES (?,?,?,?)", (value["issue_id"], value["owner_id"], digest, encoded(value)))
            return {"status": "stored"}

    def read_pending(self, issue_id: str, *, current_principal_id: str | None,
                     current_read_scopes: list[str] | None, now: str) -> dict[str, Any]:
        instant(now)
        principal, scopes = deepcopy((current_principal_id, current_read_scopes))
        if not self._identity(principal, scopes):
            return {"status": "unavailable"}
        with self._transaction():
            row = self.connection.execute("SELECT record_json FROM pending_issues WHERE issue_id=?", (issue_id,)).fetchone()
            if row is None:
                return {"status": "unavailable"}
            value = json.loads(row["record_json"])
            if self._authorized(value, principal, scopes, now) is None:
                return {"status": "unavailable"}
            return {"status": "available", "state": "pending", "record": deepcopy(value)}
