"""Explicit immutable source assertions, with authorized one-hop expansion.

Relations are trusted administrative declarations, not inferred business truth.
Only source public reads are used; now and target_time have distinct meanings.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from datetime import timezone
import hashlib
import json
from typing import Any, Iterator

from .sources import SourceStore, encoded, instant, required, scope_list, source_key


FIELDS = {"relation_id", "from_ref", "to_ref", "evidence_refs", "relation_type", "state", "scope",
          "valid_from", "valid_to", "recorded_at", "required_scopes", "rationale"}
REF_FIELDS = {"source_key", "version_id", "paragraph_id"}


def reference(value: Any) -> dict[str, Any]:
    required(isinstance(value, dict) and set(value) == REF_FIELDS, "invalid reference fields")
    source_key(value["source_key"])
    required(all(isinstance(value[k], str) and bool(value[k].strip()) for k in ("version_id", "paragraph_id")), "invalid reference identifiers")
    return deepcopy(value)


def normalize(record: Any) -> dict[str, Any]:
    required(isinstance(record, dict) and set(record) == FIELDS, "unknown or missing relation fields")
    value = deepcopy(record)
    for key in ("relation_id", "rationale"):
        required(isinstance(value[key], str) and bool(value[key].strip()), "nonempty relation ID and rationale required")
    required(value["state"] in {"established", "pending"}, "invalid relation state")
    required(value["relation_type"] in {"supplements", "replaces", "conflicts"}, "invalid relation type")
    value["from_ref"] = reference(value["from_ref"])
    value["to_ref"] = reference(value["to_ref"])
    required(isinstance(value["evidence_refs"], list) and bool(value["evidence_refs"]), "nonempty evidence required")
    refs = [reference(r) for r in value["evidence_refs"]]
    value["evidence_refs"] = [json.loads(s) for s in sorted({encoded(r) for r in refs})]
    scope = value["scope"]
    required(isinstance(scope, dict) and set(scope) == {"project", "industries", "regions", "actions"}, "invalid scope dimensions")
    required(isinstance(scope["project"], str) and bool(scope["project"].strip()), "nonempty scope project required")
    for dimension in ("industries", "regions", "actions"):
        if scope[dimension] is not None:
            scope[dimension] = scope_list(scope[dimension])
            required(bool(scope[dimension]), "scope sets cannot be empty")
    value["required_scopes"] = scope_list(value["required_scopes"])
    required(scope["project"] in value["required_scopes"], "required scopes must include relation project")
    start = instant(value["valid_from"])
    if value["valid_to"] is not None:
        required(instant(value["valid_to"]) > start, "valid_to must be strictly after valid_from")
    instant(value["recorded_at"])
    return value


def state_hash(value: dict[str, Any]) -> str:
    normalized = deepcopy(value)
    for key in ("valid_from", "valid_to", "recorded_at"):
        if normalized[key] is not None:
            normalized[key] = instant(normalized[key]).astimezone(timezone.utc).isoformat()
    return hashlib.sha256(encoded(normalized).encode("utf-8")).hexdigest()


class RelationStore:
    def __init__(self, source_store: SourceStore):
        self.sources = source_store
        self.connection = source_store.connection
        if self.connection.in_transaction:
            raise RuntimeError("relation initialization requires an idle connection")
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS relation_records (
            relation_id TEXT PRIMARY KEY, from_ref_json TEXT NOT NULL,
            state_hash TEXT NOT NULL, record_json TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS relation_from_ref ON relation_records(from_ref_json,relation_id);
        CREATE TRIGGER IF NOT EXISTS relation_no_update BEFORE UPDATE ON relation_records
            BEGIN SELECT RAISE(ABORT,'immutable relation'); END;
        CREATE TRIGGER IF NOT EXISTS relation_no_delete BEFORE DELETE ON relation_records
            BEGIN SELECT RAISE(ABORT,'immutable relation'); END;
        """)

    @contextmanager
    def _transaction(self, *, write: bool = False) -> Iterator[None]:
        if self.connection.in_transaction:
            raise RuntimeError("relation calls require an idle shared connection")
        self.connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield
            self.connection.execute("COMMIT")
        except BaseException:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    @staticmethod
    def _identity(scopes: Any) -> bool:
        return isinstance(scopes, list) and bool(scopes) and all(isinstance(s, str) and bool(s.strip()) for s in scopes)

    def _read(self, ref: dict[str, Any], scopes: list[str], now: str, cache: dict[str, Any]) -> dict[str, Any] | None:
        key = encoded(ref)
        if key not in cache:
            result = self.sources.read_paragraph(ref["source_key"], ref["version_id"], ref["paragraph_id"], current_read_scopes=scopes, now=now)
            cache[key] = result if result["status"] == "available" else None
        return cache[key]

    def _authorized(self, record: dict[str, Any], scopes: list[str], now: str, cache: dict[str, Any]) -> dict[str, Any] | None:
        if not set(record["required_scopes"]).issubset(scopes) or instant(record["recorded_at"]) > instant(now):
            return None
        refs = [record["from_ref"], record["to_ref"], *record["evidence_refs"]]
        for ref in refs:
            if self._read(ref, scopes, now, cache) is None:
                return None
        return {"relation": deepcopy(record),
                "from": {"ref": deepcopy(record["from_ref"]), "source": deepcopy(cache[encoded(record["from_ref"])])},
                "to": {"ref": deepcopy(record["to_ref"]), "source": deepcopy(cache[encoded(record["to_ref"])])},
                "evidence": [{"ref": deepcopy(ref), "source": deepcopy(cache[encoded(ref)])} for ref in record["evidence_refs"]]}

    def register_relation(self, record: dict[str, Any], *, current_read_scopes: list[str] | None, now: str) -> dict[str, str]:
        value = normalize(record)
        clock = instant(now)
        required(instant(value["recorded_at"]) <= clock, "recorded_at cannot be after now")
        if not self._identity(current_read_scopes):
            return {"status": "unavailable"}
        with self._transaction(write=True):
            existing = self.connection.execute("SELECT * FROM relation_records WHERE relation_id=?", (value["relation_id"],)).fetchone()
            cache: dict[str, Any] = {}
            # Even conflict/unchanged must first authorize the original relation.
            if existing is not None and self._authorized(json.loads(existing["record_json"]), current_read_scopes, now, cache) is None:
                return {"status": "unavailable"}
            if self._authorized(value, current_read_scopes, now, cache) is None:
                return {"status": "unavailable"}
            for ref in [value["from_ref"], value["to_ref"], *value["evidence_refs"]]:
                source = cache[encoded(ref)]
                required(instant(value["recorded_at"]) >= max(instant(source["published_at"]), instant(source["ingested_at"])), "recorded_at precedes reference visibility")
            digest = state_hash(value)
            if existing is not None:
                return {"status": "unchanged" if existing["state_hash"] == digest else "conflict"}
            self.connection.execute("INSERT INTO relation_records VALUES (?,?,?,?)", (value["relation_id"], encoded(value["from_ref"]), digest, encoded(value)))
            return {"status": "stored"}

    def expand_one_hop(self, seed_ref: dict[str, Any], *, query_scope: dict[str, str], target_time: str,
                       current_read_scopes: list[str] | None, now: str) -> dict[str, Any]:
        seed = reference(seed_ref)
        instant(now)
        target = instant(target_time)
        required(isinstance(query_scope, dict) and set(query_scope) == {"project", "industry", "region", "action"}, "complete query scope required")
        required(all(isinstance(v, str) and bool(v.strip()) for v in query_scope.values()), "nonempty exact query scope identifiers required")
        if not self._identity(current_read_scopes):
            return {"status": "unavailable"}
        with self._transaction():
            cache: dict[str, Any] = {}
            if self._read(seed, current_read_scopes, now, cache) is None:
                return {"status": "unavailable"}
            rows = self.connection.execute("SELECT record_json FROM relation_records WHERE from_ref_json=? ORDER BY relation_id", (encoded(seed),)).fetchall()
            result: dict[str, Any] = {"status": "available", "relations": [], "checks": []}
            for row in rows:
                record = json.loads(row["record_json"])
                scope = record["scope"]
                if scope["project"] != query_scope["project"]:
                    continue
                if any(scope[plural] is not None and query_scope[singular] not in scope[plural]
                       for plural, singular in (("industries", "industry"), ("regions", "region"), ("actions", "action"))):
                    continue
                visible = self._authorized(record, current_read_scopes, now, cache)
                if visible is None:
                    continue
                start, end = instant(record["valid_from"]), instant(record["valid_to"]) if record["valid_to"] else None
                visible["temporal_status"] = "future" if target < start else "expired" if end is not None and target >= end else "within_interval"
                if record["state"] == "pending":
                    visible["needs_confirmation"] = True
                    result["checks"].append(visible)
                else:
                    result["relations"].append(visible)
            return result
