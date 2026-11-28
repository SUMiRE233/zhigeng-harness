"""Transactional immutable source versions with current permission gates.

Only trusted caller-supplied data is accepted. No authentication, Gold reader,
business-rule interpretation, network integration or search is implemented.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any, Callable
from uuid import uuid4


UNAVAILABLE = {"status": "unavailable"}
DOCUMENT_FIELDS = ("id", "title", "project", "kind", "published_at", "effective_from",
                   "logical_source_id", "paragraphs", "content_sha256")


def encoded(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def required(value: bool, message: str) -> None:
    if not value:
        raise ValueError(message)


def instant(value: str) -> datetime:
    required(isinstance(value, str), "time must be an ISO 8601 string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    required(parsed.tzinfo is not None and parsed.utcoffset() is not None, "time must include timezone")
    return parsed


def scope_list(value: Any) -> list[str]:
    required(isinstance(value, list) and all(isinstance(v, str) and bool(v.strip()) for v in value), "scopes must be a list of nonempty strings")
    return sorted(set(value))


def source_key(value: dict[str, str]) -> tuple[str, str]:
    required(isinstance(value, dict) and set(value) == {"namespace", "upstream_source_id"}, "invalid source key")
    result = value["namespace"], value["upstream_source_id"]
    required(all(isinstance(v, str) and bool(v.strip()) for v in result), "source key fields must be nonempty")
    return result


def validated(item: dict[str, Any]) -> dict[str, Any]:
    key = source_key(item["source_key"])
    original = item["document"]
    required(isinstance(original, dict) and set(original) == set(DOCUMENT_FIELDS), "document fields mismatch")
    doc = deepcopy(original)
    for field in ("id", "title", "project", "kind", "logical_source_id"):
        required(isinstance(doc[field], str) and bool(doc[field].strip()), "document metadata must be nonempty")
    published = instant(doc["published_at"])
    if doc["effective_from"] is not None:
        instant(doc["effective_from"])
    ingested = instant(item["ingested_at"])
    required(ingested >= published, "ingested_at precedes publication")
    paragraphs = doc["paragraphs"]
    required(isinstance(paragraphs, list) and bool(paragraphs), "paragraphs required")
    ids = []
    for paragraph in paragraphs:
        required(isinstance(paragraph, dict) and set(paragraph) == {"id", "text"}, "invalid paragraph fields")
        required(isinstance(paragraph["id"], str) and bool(paragraph["id"].strip()) and isinstance(paragraph["text"], str), "invalid paragraph")
        ids.append(paragraph["id"])
    required(len(set(ids)) == len(ids), "duplicate paragraph pointer")
    actual = hashlib.sha256("\n".join(p["text"] for p in paragraphs).encode("utf-8")).hexdigest()
    required(doc["content_sha256"] == actual, "source body hash mismatch")
    trust = deepcopy(item["trusted_source"])
    required(isinstance(trust, dict), "trusted source must be a mapping")
    allowed = {"issuer_authenticated", "publication_class", "publisher_id", "authorized_scope", "provenance", "confirmation_status"}
    required(set(trust) <= allowed and {"issuer_authenticated", "publication_class", "publisher_id", "authorized_scope"} <= set(trust), "trusted fields mismatch")
    required(type(trust["issuer_authenticated"]) is bool, "issuer_authenticated must be boolean")
    required(isinstance(trust["publication_class"], str) and bool(trust["publication_class"].strip()), "publication class required")
    required(trust["publisher_id"] is None or (isinstance(trust["publisher_id"], str) and bool(trust["publisher_id"].strip())), "invalid publisher identity")
    for field in ("provenance", "confirmation_status"):
        if field in trust:
            required(isinstance(trust[field], str), "trusted metadata must be a string")
    trust["authorized_scope"] = scope_list(trust["authorized_scope"])
    scopes = scope_list(item["read_scopes"])
    state = {"document": doc, "read_scopes": scopes, "trusted_source": trust}
    return {"key": key, **state, "state_hash": hashlib.sha256(encoded(state).encode()).hexdigest(),
            "ingested_at": item["ingested_at"], "event_epoch": ingested.timestamp()}


class SourceStore:
    """One connection per instance. Writers serialize with BEGIN IMMEDIATE.

    The failure hook is a test-only callback before activation, after all version
    inserts. It must not write through this connection; another reader may inspect
    the previous committed snapshot. SQLite's default rollback journal is enough.
    """

    def __init__(self, database: str | Path):
        self.database = Path(database)
        self.connection = sqlite3.connect(str(self.database), isolation_level=None, timeout=5)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS releases (
            release_id TEXT PRIMARY KEY, committed_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sources (
            source_id TEXT PRIMARY KEY, namespace TEXT NOT NULL, upstream_source_id TEXT NOT NULL,
            active_version_id TEXT, latest_event_epoch REAL NOT NULL,
            UNIQUE(namespace, upstream_source_id));
        CREATE TABLE IF NOT EXISTS versions (
            version_id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(source_id),
            release_id TEXT NOT NULL REFERENCES releases(release_id), state_hash TEXT NOT NULL,
            document_json TEXT NOT NULL, read_scopes_json TEXT NOT NULL, trusted_json TEXT NOT NULL,
            ingested_at TEXT NOT NULL, event_epoch REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS release_entries (
            release_id TEXT NOT NULL REFERENCES releases(release_id),
            source_id TEXT NOT NULL REFERENCES sources(source_id), version_id TEXT NOT NULL REFERENCES versions(version_id),
            PRIMARY KEY(release_id,source_id));
        CREATE TABLE IF NOT EXISTS faults (
            fault_id TEXT PRIMARY KEY, occurred_at TEXT NOT NULL, operation TEXT NOT NULL,
            error_type TEXT NOT NULL, source_keys_json TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS source_operations (
            operation_id TEXT PRIMARY KEY, request_digest TEXT NOT NULL,
            operation_digest TEXT NOT NULL, receipt_json TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS source_operation_no_update BEFORE UPDATE ON source_operations
            BEGIN SELECT RAISE(ABORT,'immutable source operation'); END;
        CREATE TRIGGER IF NOT EXISTS source_operation_no_delete BEFORE DELETE ON source_operations
            BEGIN SELECT RAISE(ABORT,'immutable source operation'); END;
        CREATE TRIGGER IF NOT EXISTS immutable_version_update BEFORE UPDATE ON versions
            BEGIN SELECT RAISE(ABORT,'immutable version'); END;
        CREATE TRIGGER IF NOT EXISTS immutable_version_delete BEFORE DELETE ON versions
            BEGIN SELECT RAISE(ABORT,'immutable version'); END;
        """)

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> SourceStore:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    @staticmethod
    def new_request_digest(item: dict[str, Any]) -> str:
        """Complete create-only request digest, including fixed ingestion time."""
        required(isinstance(item, dict) and set(item) == {"source_key", "document", "read_scopes", "trusted_source", "ingested_at"}, "new source request fields mismatch")
        value = validated(item)
        doc = deepcopy(value["document"])
        for key in ("published_at", "effective_from"):
            if doc[key] is not None:
                doc[key] = instant(doc[key]).astimezone(timezone.utc).isoformat()
        canonical = {"source_key": list(value["key"]), "document": doc,
                     "read_scopes": value["read_scopes"], "trusted_source": value["trusted_source"],
                     "ingested_at": instant(value["ingested_at"]).astimezone(timezone.utc).isoformat()}
        return hashlib.sha256(encoded(canonical).encode()).hexdigest()

    def publish_new_once(self, item: dict[str, Any], operation_id: str, operation_digest: str) -> dict[str, Any]:
        """Atomic create-only source + durable operation receipt; no ACL grant.

        Replays return the original receipt without reactivating its version.
        This is a trusted administrative API; callers enforce current authority.
        """
        request_digest = self.new_request_digest(item)
        value = validated(item)
        required(all(isinstance(x, str) and bool(x.strip()) for x in (operation_id, operation_digest)), "operation identity and digest required")
        db = self.connection
        if db.in_transaction:
            raise RuntimeError("create-only publication requires idle connection")
        db.execute("BEGIN IMMEDIATE")
        try:
            old = db.execute("SELECT * FROM source_operations WHERE operation_id=?", (operation_id,)).fetchone()
            if old:
                result = ({**json.loads(old["receipt_json"]), "replayed": True}
                          if old["request_digest"] == request_digest and old["operation_digest"] == operation_digest
                          else {"status": "conflict"})
                db.execute("COMMIT")
                return result
            if db.execute("SELECT 1 FROM sources WHERE namespace=? AND upstream_source_id=?", value["key"]).fetchone():
                db.execute("ROLLBACK")
                return {"status": "conflict"}
            sid, vid, rid = uuid4().hex, uuid4().hex, uuid4().hex
            db.execute("INSERT INTO releases VALUES (?,?)", (rid, datetime.now(timezone.utc).isoformat()))
            db.execute("INSERT INTO sources VALUES (?,?,?,?,?)", (sid, *value["key"], vid, value["event_epoch"]))
            db.execute("INSERT INTO versions VALUES (?,?,?,?,?,?,?,?,?)", (vid, sid, rid, value["state_hash"], encoded(value["document"]), encoded(value["read_scopes"]), encoded(value["trusted_source"]), value["ingested_at"], value["event_epoch"]))
            db.execute("INSERT INTO release_entries VALUES (?,?,?)", (rid, sid, vid))
            result = {"status": "published", "operation_id": operation_id, "operation_digest": operation_digest,
                      "request_digest": request_digest, "source_key": deepcopy(item["source_key"]),
                      "version_id": vid, "release_id": rid, "replayed": False}
            db.execute("INSERT INTO source_operations VALUES (?,?,?,?)", (operation_id, request_digest, operation_digest, encoded(result)))
            db.execute("COMMIT")
            return result
        except Exception as error:
            if db.in_transaction:
                db.execute("ROLLBACK")
            return {"status": "failed", "error_type": type(error).__name__}

    def publish_batch(self, items: list[dict[str, Any]], *, before_activate: Callable[[], None] | None = None) -> dict[str, Any]:
        """Publish explicit sources atomically; operational retries don't version state.

        ValueError means invalid input; a stale/different same-time event returns
        conflict; transaction failure returns failed plus a durable fault ID.
        This publisher is an administrative trusted boundary, not a public route.
        """
        required(isinstance(items, list) and bool(items), "nonempty explicit batch required")
        batch = [validated(item) for item in items]
        required(len({b["key"] for b in batch}) == len(batch), "duplicate source key in batch")
        db = self.connection
        db.execute("BEGIN IMMEDIATE")
        try:
            pending = []
            for item in batch:
                current = db.execute("SELECT s.*,v.state_hash,v.release_id FROM sources s LEFT JOIN versions v ON v.version_id=s.active_version_id WHERE s.namespace=? AND s.upstream_source_id=?", item["key"]).fetchone()
                if current and (item["event_epoch"] < current["latest_event_epoch"] or (item["event_epoch"] == current["latest_event_epoch"] and item["state_hash"] != current["state_hash"])):
                    db.execute("ROLLBACK")
                    return {"status": "conflict", "reason": "stale_or_ambiguous_event", "source_key": dict(zip(("namespace", "upstream_source_id"), item["key"]))}
                pending.append((item, current, current is None or current["state_hash"] != item["state_hash"]))
            changed = any(flag for _, _, flag in pending)
            release_id = uuid4().hex if changed else None
            if changed:
                db.execute("INSERT INTO releases VALUES (?,?)", (release_id, datetime.now(timezone.utc).isoformat()))
            versions = []
            activations = []
            for item, current, flag in pending:
                source_id = current["source_id"] if current else uuid4().hex
                if not current:
                    db.execute("INSERT INTO sources VALUES (?,?,?,?,?)", (source_id, *item["key"], None, item["event_epoch"]))
                version_id = uuid4().hex if flag else current["active_version_id"]
                if flag:
                    db.execute("INSERT INTO versions VALUES (?,?,?,?,?,?,?,?,?)", (version_id, source_id, release_id, item["state_hash"], encoded(item["document"]), encoded(item["read_scopes"]), encoded(item["trusted_source"]), item["ingested_at"], item["event_epoch"]))
                if changed:
                    db.execute("INSERT INTO release_entries VALUES (?,?,?)", (release_id, source_id, version_id))
                activations.append((version_id, item["event_epoch"], source_id))
                versions.append({"source_key": dict(zip(("namespace", "upstream_source_id"), item["key"])), "version_id": version_id,
                                 "release_id": release_id if flag else current["release_id"], "status": "published" if flag else "unchanged"})
            if changed and before_activate is not None:
                before_activate()
            for activation in activations:
                db.execute("UPDATE sources SET active_version_id=?,latest_event_epoch=? WHERE source_id=?", activation)
            db.execute("COMMIT")
            release_ids = list(dict.fromkeys(v["release_id"] for v in versions))
            return {"status": "published" if changed else "unchanged", "release_id": release_id if changed else release_ids[0] if len(release_ids) == 1 else None,
                    "release_ids": [release_id] if changed else release_ids, "versions": versions}
        except Exception as error:
            if db.in_transaction:
                db.execute("ROLLBACK")
            fault_id = uuid4().hex
            # Separate transaction, after rollback; no sensitive exception text.
            db.execute("INSERT INTO faults VALUES (?,?,?,?,?)", (fault_id, datetime.now(timezone.utc).isoformat(), "publish_batch", type(error).__name__, encoded([b["key"] for b in batch])))
            return {"status": "failed", "fault_id": fault_id, "error_type": type(error).__name__}

    def _current(self, key: dict[str, str]) -> sqlite3.Row | None:
        return self.connection.execute("SELECT v.* FROM sources s JOIN versions v ON v.version_id=s.active_version_id WHERE s.namespace=? AND s.upstream_source_id=?", source_key(key)).fetchone()

    @staticmethod
    def _allowed(row: sqlite3.Row, scopes: set[str], now: datetime) -> bool:
        doc = json.loads(row["document_json"])
        return (doc["project"] in scopes and bool(scopes.intersection(json.loads(row["read_scopes_json"])))
                and instant(doc["published_at"]) <= now and instant(row["ingested_at"]) <= now)

    @staticmethod
    def _identity(scopes: Any) -> set[str]:
        if not isinstance(scopes, list) or not scopes or not all(isinstance(s, str) and bool(s.strip()) for s in scopes):
            return set()
        return set(scopes)

    @staticmethod
    def _visible(row: sqlite3.Row) -> dict[str, Any]:
        return {"status": "available", "version_id": row["version_id"], "release_id": row["release_id"],
                "document": json.loads(row["document_json"]), "read_scopes": json.loads(row["read_scopes_json"]),
                "trusted_source": json.loads(row["trusted_json"]), "ingested_at": row["ingested_at"]}

    def read_current(self, key: dict[str, str], *, current_read_scopes: list[str] | None, now: str) -> dict[str, Any]:
        clock = instant(now)
        scopes = self._identity(current_read_scopes)
        if not scopes:
            return dict(UNAVAILABLE)
        row = self._current(key)
        return self._visible(row) if row and self._allowed(row, scopes, clock) else dict(UNAVAILABLE)

    def list_current(self, *, current_read_scopes: list[str] | None, now: str) -> dict[str, Any]:
        clock = instant(now)
        scopes = self._identity(current_read_scopes)
        if not scopes:
            return dict(UNAVAILABLE)
        rows = self.connection.execute("SELECT s.namespace,s.upstream_source_id,v.* FROM sources s JOIN versions v ON v.version_id=s.active_version_id ORDER BY s.namespace,s.upstream_source_id").fetchall()
        return {"status": "available", "sources": [{"source_key": {"namespace": r["namespace"], "upstream_source_id": r["upstream_source_id"]}, **self._visible(r)} for r in rows if self._allowed(r, scopes, clock)]}

    def read_paragraph(self, key: dict[str, str], version_id: str, paragraph_id: str, *, current_read_scopes: list[str] | None, now: str) -> dict[str, Any]:
        clock = instant(now)
        scopes = self._identity(current_read_scopes)
        if not scopes:
            return dict(UNAVAILABLE)
        # A single SELECT gets current and historical rows under one SQLite read
        # snapshot, so a concurrent ACL change cannot be bypassed by split reads.
        ns, upstream = source_key(key)
        rows = self.connection.execute("SELECT s.active_version_id AS current_id,v.* FROM sources s JOIN versions v ON v.source_id=s.source_id WHERE s.namespace=? AND s.upstream_source_id=? AND (v.version_id=s.active_version_id OR v.version_id=?)", (ns, upstream, version_id)).fetchall()
        current = next((r for r in rows if r["version_id"] == r["current_id"]), None)
        historical = next((r for r in rows if r["version_id"] == version_id), None)
        if not current or not historical or not self._allowed(current, scopes, clock) or not self._allowed(historical, scopes, clock):
            return dict(UNAVAILABLE)
        doc = json.loads(historical["document_json"])
        paragraph = next((p for p in doc["paragraphs"] if p["id"] == paragraph_id), None)
        if paragraph is None:
            return dict(UNAVAILABLE)
        return {"status": "available", "version_id": historical["version_id"], "paragraph": paragraph,
                "content_sha256": doc["content_sha256"], "published_at": doc["published_at"],
                "effective_from": doc["effective_from"], "ingested_at": historical["ingested_at"]}

