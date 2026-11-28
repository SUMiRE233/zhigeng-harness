"""Personal immutable history, gated by current source permissions per call.

Dependency coverage and caller identity are trusted declarations. This component
constructs context; it never calls a model or claims successful business resume.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from datetime import timezone
import hashlib
import json
from typing import Any, Iterator

from .sources import SourceStore, encoded, instant, required, scope_list, source_key


FIELDS = {"record_id", "session_id", "owner_id", "question", "answer", "required_scopes", "created_at", "dependencies"}
DEP_FIELDS = {"source_key", "version_id", "paragraph_id"}


def unavailable() -> dict[str, str]:
    return {"status": "unavailable"}


def normalize_dependencies(dependencies: Any) -> list[dict[str, Any]]:
    required(isinstance(dependencies, list) and bool(dependencies), "nonempty dependencies required")
    unique = {}
    for dep in dependencies:
        required(isinstance(dep, dict) and set(dep) == DEP_FIELDS, "invalid dependency fields")
        source_key(dep["source_key"])
        required(all(isinstance(dep[k], str) and bool(dep[k].strip()) for k in ("version_id", "paragraph_id")), "invalid dependency identifier")
        unique[encoded(dep)] = deepcopy(dep)
    return [unique[key] for key in sorted(unique)]


def normalize(record: Any) -> dict[str, Any]:
    required(isinstance(record, dict) and FIELDS <= set(record) <= FIELDS | {"parent_record_ids"}, "unknown or missing record fields")
    result = deepcopy(record)
    for field in ("record_id", "session_id", "owner_id", "question", "answer"):
        required(isinstance(result[field], str) and bool(result[field].strip()), "nonempty record text/identifiers required")
    instant(result["created_at"])
    result["required_scopes"] = scope_list(result["required_scopes"])
    required(bool(result["required_scopes"]), "nonempty required_scopes required")
    result["dependencies"] = normalize_dependencies(result["dependencies"])
    parents = result.get("parent_record_ids", [])
    required(isinstance(parents, list) and all(isinstance(p, str) and bool(p.strip()) for p in parents), "invalid parent identifiers")
    result["parent_record_ids"] = sorted(set(parents))
    return result


def record_hash(record: dict[str, Any]) -> str:
    canonical = deepcopy(record)
    canonical["created_at"] = instant(canonical["created_at"]).astimezone(timezone.utc).isoformat()
    return hashlib.sha256(encoded(canonical).encode("utf-8")).hexdigest()


class HistoryStore:
    def __init__(self, source_store: SourceStore):
        self.sources = source_store
        self.connection = source_store.connection
        if self.connection.in_transaction:
            raise RuntimeError("history initialization requires an idle connection")
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS history_records (
            record_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, owner_id TEXT NOT NULL,
            created_epoch REAL NOT NULL, state_hash TEXT NOT NULL, record_json TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS history_session_owner ON history_records(session_id,owner_id,created_epoch,record_id);
        CREATE TABLE IF NOT EXISTS history_dependencies (
            record_id TEXT NOT NULL REFERENCES history_records(record_id), ordinal INTEGER NOT NULL,
            source_key_json TEXT NOT NULL, version_id TEXT NOT NULL, paragraph_id TEXT NOT NULL,
            PRIMARY KEY(record_id,ordinal));
        CREATE TRIGGER IF NOT EXISTS history_records_no_update BEFORE UPDATE ON history_records
            BEGIN SELECT RAISE(ABORT,'immutable history'); END;
        CREATE TRIGGER IF NOT EXISTS history_records_no_delete BEFORE DELETE ON history_records
            BEGIN SELECT RAISE(ABORT,'immutable history'); END;
        CREATE TRIGGER IF NOT EXISTS history_dependencies_no_update BEFORE UPDATE ON history_dependencies
            BEGIN SELECT RAISE(ABORT,'immutable history dependencies'); END;
        CREATE TRIGGER IF NOT EXISTS history_dependencies_no_delete BEFORE DELETE ON history_dependencies
            BEGIN SELECT RAISE(ABORT,'immutable history dependencies'); END;
        """)

    @contextmanager
    def _transaction(self, *, write: bool = False) -> Iterator[None]:
        if self.connection.in_transaction:
            raise RuntimeError("history calls require an idle shared connection")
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

    def _load(self, row: Any) -> dict[str, Any]:
        record = json.loads(row["record_json"])
        deps = self.connection.execute("SELECT * FROM history_dependencies WHERE record_id=? ORDER BY ordinal", (row["record_id"],)).fetchall()
        record["dependencies"] = [{"source_key": json.loads(d["source_key_json"]), "version_id": d["version_id"], "paragraph_id": d["paragraph_id"]} for d in deps]
        required(bool(deps), "stored history missing dependencies")
        return record

    def _check_dependencies(self, dependencies: list[dict[str, Any]], scopes: list[str], now: str) -> list[dict[str, Any]] | None:
        citations = []
        for dep in dependencies:
            result = self.sources.read_paragraph(dep["source_key"], dep["version_id"], dep["paragraph_id"], current_read_scopes=scopes, now=now)
            if result["status"] != "available":
                return None
            citations.append({**deepcopy(dep), "source": result})
        return citations

    def _authorized(self, row: Any, principal: str, scopes: list[str], now: str) -> dict[str, Any] | None:
        if row is None or row["owner_id"] != principal or row["created_epoch"] > instant(now).timestamp():
            return None
        record = self._load(row)
        if not set(record["required_scopes"]).issubset(scopes):
            return None
        citations = self._check_dependencies(record["dependencies"], scopes, now)
        return {"record": record, "citations": citations} if citations is not None else None

    def append_record(self, record: dict[str, Any], *, current_principal_id: str | None,
                      current_read_scopes: list[str] | None, now: str) -> dict[str, Any]:
        value = normalize(record)
        clock = instant(now)
        if not self._identity(current_principal_id, current_read_scopes) or current_principal_id != value["owner_id"]:
            return unavailable()
        if instant(value["created_at"]) > clock or not set(value["required_scopes"]).issubset(current_read_scopes):
            return unavailable()
        with self._transaction(write=True):
            existing = self.connection.execute("SELECT * FROM history_records WHERE record_id=?", (value["record_id"],)).fetchone()
            if existing is not None and existing["owner_id"] != current_principal_id:
                return unavailable()
            parents = []
            for parent_id in value["parent_record_ids"]:
                if parent_id == value["record_id"]:
                    return unavailable()
                row = self.connection.execute("SELECT * FROM history_records WHERE record_id=?", (parent_id,)).fetchone()
                if row is None or row["session_id"] != value["session_id"]:
                    return unavailable()
                parent = self._authorized(row, current_principal_id, current_read_scopes, now)
                if parent is None:
                    return unavailable()
                # Derivation cannot become visible before its parent. Compare
                # timezone-aware instants, allow equality, never rewrite input.
                if instant(value["created_at"]) < instant(parent["record"]["created_at"]):
                    return unavailable()
                parents.append(parent["record"])
            value["required_scopes"] = sorted(set(value["required_scopes"]).union(*(set(p["required_scopes"]) for p in parents)))
            value["dependencies"] = normalize_dependencies(value["dependencies"] + [d for p in parents for d in p["dependencies"]])
            if not set(value["required_scopes"]).issubset(current_read_scopes):
                return unavailable()
            if self._check_dependencies(value["dependencies"], current_read_scopes, now) is None:
                return unavailable()
            state_hash = record_hash(value)
            if existing is not None:
                return {"status": "unchanged"} if existing["state_hash"] == state_hash else {"status": "conflict"}
            payload = {k: v for k, v in value.items() if k != "dependencies"}
            self.connection.execute("INSERT INTO history_records VALUES (?,?,?,?,?,?)", (value["record_id"], value["session_id"], value["owner_id"], instant(value["created_at"]).timestamp(), state_hash, encoded(payload)))
            for index, dep in enumerate(value["dependencies"]):
                self.connection.execute("INSERT INTO history_dependencies VALUES (?,?,?,?,?)", (value["record_id"], index, encoded(dep["source_key"]), dep["version_id"], dep["paragraph_id"]))
            return {"status": "stored"}

    def read_record(self, record_id: str, *, current_principal_id: str | None,
                    current_read_scopes: list[str] | None, now: str) -> dict[str, Any]:
        instant(now)
        if not self._identity(current_principal_id, current_read_scopes):
            return unavailable()
        with self._transaction():
            row = self.connection.execute("SELECT * FROM history_records WHERE record_id=?", (record_id,)).fetchone()
            result = self._authorized(row, current_principal_id, current_read_scopes, now)
            if result is None:
                return unavailable()
            return {"status": "available", **result, "meaning": "historical_answer_with_original_citations"}

    def prepare_resume_context(self, session_id: str, *, current_principal_id: str | None,
                               current_read_scopes: list[str] | None, now: str) -> dict[str, Any]:
        instant(now)
        if not self._identity(current_principal_id, current_read_scopes):
            return unavailable()
        with self._transaction():
            rows = self.connection.execute("SELECT * FROM history_records WHERE session_id=? AND owner_id=? ORDER BY created_epoch,record_id", (session_id, current_principal_id)).fetchall()
            messages = []
            for row in rows:
                result = self._authorized(row, current_principal_id, current_read_scopes, now)
                if result is not None:
                    messages.extend([{"role": "user", "content": result["record"]["question"]},
                                     {"role": "assistant", "content": result["record"]["answer"]}])
            return {"status": "prepared", "messages": messages} if messages else unavailable()
