"""Three-stage synthetic publication, with durable create-only source recovery."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from threading import RLock

from .sources import encoded, instant, required, scope_list


def digest(value):
    return hashlib.sha256(encoded(value).encode()).hexdigest()


class LocalPublicationRegistry:
    def __init__(self):
        self._records = {}
        self._lock = RLock()

    def set(self, principal_id, record):
        required(isinstance(principal_id, str) and bool(principal_id.strip()), "principal required")
        required(set(record) == {"active", "projects", "namespaces", "read_scopes", "grantable_read_scopes", "valid_from", "valid_to", "revision"}, "publication grant fields mismatch")
        value = deepcopy(record)
        required(type(value["active"]) is bool and isinstance(value["revision"], str) and bool(value["revision"].strip()), "invalid grant state/revision")
        for key in ("projects", "namespaces", "read_scopes", "grantable_read_scopes"):
            value[key] = scope_list(value[key])
        required(all(n.startswith("synthetic-") for n in value["namespaces"]), "only synthetic namespaces allowed")
        start = instant(value["valid_from"])
        if value["valid_to"] is not None:
            required(instant(value["valid_to"]) > start, "invalid grant interval")
        with self._lock:
            self._records[principal_id] = value

    def snapshot(self, principal):
        with self._lock:
            return deepcopy(self._records.get(principal))


class SyntheticPublication:
    def __init__(self, sources, intake, registry):
        self.sources, self.intake, self.registry = sources, intake, registry
        self.db = sources.connection
        if self.db.in_transaction:
            raise RuntimeError("publication requires idle connection")
        # Public connection metadata only; no reads of other component tables.
        own = [r[2] for r in self.db.execute("PRAGMA database_list") if r[1] == "main"]
        other = [r[2] for r in intake.pending.connection.execute("PRAGMA database_list") if r[1] == "main"]
        required(own == other and bool(own[0]), "publication and intake must share file database")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS publication_intents(command_id TEXT PRIMARY KEY, principal_id TEXT NOT NULL, digest TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS publication_links(command_id TEXT PRIMARY KEY REFERENCES publication_intents(command_id), receipt TEXT NOT NULL, linked_at TEXT NOT NULL, revision TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS publication_facts(id INTEGER PRIMARY KEY,command_id TEXT NOT NULL,stage TEXT NOT NULL,outcome TEXT NOT NULL,clock TEXT NOT NULL,revision TEXT NOT NULL,wall_time TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS publication_intent_no_update BEFORE UPDATE ON publication_intents BEGIN SELECT RAISE(ABORT,'immutable intent'); END;
        CREATE TRIGGER IF NOT EXISTS publication_intent_no_delete BEFORE DELETE ON publication_intents BEGIN SELECT RAISE(ABORT,'immutable intent'); END;
        CREATE TRIGGER IF NOT EXISTS publication_link_no_update BEFORE UPDATE ON publication_links BEGIN SELECT RAISE(ABORT,'immutable link'); END;
        CREATE TRIGGER IF NOT EXISTS publication_link_no_delete BEFORE DELETE ON publication_links BEGIN SELECT RAISE(ABORT,'immutable link'); END;
        """)

    @contextmanager
    def _tx(self):
        if self.db.in_transaction:
            raise RuntimeError("publication phase requires idle connection")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def _load(self, command_id):
        row = self.db.execute("SELECT payload FROM publication_intents WHERE command_id=?", (command_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def _phase_clock_visible(self, intent, now):
        """Conservative current-state API: never travel before a known phase.

        Compare actual instants, not ISO strings. Failed/unconfirmed attempts are
        knowledge too and must not be bypassed by backdating a recovery call.
        """
        cid = intent["command"]["command_id"]
        times = [intent["received_at"]]
        times.extend(r[0] for r in self.db.execute("SELECT clock FROM publication_facts WHERE command_id=?", (cid,)))
        times.extend(r[0] for r in self.db.execute("SELECT linked_at FROM publication_links WHERE command_id=?", (cid,)))
        clock = instant(now)
        return all(instant(value) <= clock for value in times)

    def _auth(self, command, auth_context, now, intent=None):
        clock = instant(now)
        auth = deepcopy(auth_context)
        if not isinstance(auth, dict) or set(auth) != {"principal_id", "authenticated"} or auth["authenticated"] is not True or not isinstance(auth["principal_id"], str):
            return None
        principal = auth["principal_id"]
        if intent and (intent["principal_id"] != principal or not self._phase_clock_visible(intent, now)):
            return None
        grant = self.registry.snapshot(principal)
        if not grant or not grant["active"] or clock < instant(grant["valid_from"]) or (grant["valid_to"] and clock >= instant(grant["valid_to"])):
            return None
        item = command["source_item"]
        if (item["document"]["project"] not in grant["projects"] or item["source_key"]["namespace"] not in grant["namespaces"]
                or not set(item["read_scopes"]).issubset(grant["grantable_read_scopes"])
                or not set(item["trusted_source"]["authorized_scope"]).issubset(grant["projects"])):
            return None
        event = self.intake.read_event(command["event_id"], auth_context=auth, now=now)
        if event["status"] != "available":
            return None
        if intent and digest(event["record"]) != intent["event_digest"]:
            return None
        return principal, grant, event["record"]

    def _fact(self, cid, stage, outcome, now, revision):
        intent = self._load(cid)
        required(intent is not None and self._phase_clock_visible(intent, now), "clock precedes persisted publication phase")
        self.db.execute("INSERT INTO publication_facts(command_id,stage,outcome,clock,revision,wall_time) VALUES (?,?,?,?,?,?)", (cid, stage, outcome, now, revision, datetime.now(timezone.utc).isoformat()))

    def prepare_command(self, command, *, auth_context, now):
        required(isinstance(command, dict) and set(command) == {"command_id", "event_id", "source_item", "created_at"}, "command fields mismatch")
        command = deepcopy(command)
        required(all(isinstance(command[k], str) and bool(command[k].strip()) for k in ("command_id", "event_id")), "command/event ID required")
        source_digest = self.sources.new_request_digest(command["source_item"])
        required(command["source_item"]["source_key"]["namespace"].startswith("synthetic-"), "only synthetic source namespace allowed")
        created = instant(command["created_at"])
        required(created <= instant(now), "command creation after now")
        for time in (command["source_item"]["document"]["published_at"], command["source_item"]["ingested_at"]):
            required(instant(time) >= created, "source time precedes command")
        original = self._load(command["command_id"])
        if original and self._auth(original["command"], auth_context, now, original) is None:
            return {"status": "unavailable"}
        authorization = self._auth(command, auth_context, now)
        if authorization is None:
            return {"status": "unavailable"}
        principal, grant, event = authorization
        required(created >= instant(event["received_at"]), "command precedes received event")
        fixed = {"command_id": command["command_id"], "event_id": command["event_id"], "source_digest": source_digest,
                 "created_at": created.astimezone(timezone.utc).isoformat(), "principal_id": principal, "event_digest": digest(event)}
        binding = digest(fixed)
        payload = {"command": command, "principal_id": principal, "event_digest": digest(event), "source_digest": source_digest,
                   "body_hash": command["source_item"]["document"]["content_sha256"], "digest": binding,
                   "operation_id": "synthetic-publication:" + digest({"principal": principal, "command_id": command["command_id"]}),
                   "received_at": now, "prepare_revision": grant["revision"]}
        with self._tx():
            existing = self._load(command["command_id"])
            if existing:
                if original is None or existing["digest"] != original["digest"]:
                    return {"status": "unavailable"}
                if not self._phase_clock_visible(existing, now):
                    return {"status": "unavailable"}
                return {"status": "intent_recorded" if existing["digest"] == binding else "conflict"}
            self.db.execute("INSERT INTO publication_intents VALUES (?,?,?,?)", (command["command_id"], principal, binding, encoded(payload)))
            self._fact(command["command_id"], "intent", "recorded", now, grant["revision"])
        return {"status": "intent_recorded"}

    def _verify_receipt(self, intent, receipt, grant, now):
        item = intent["command"]["source_item"]
        if receipt.get("request_digest") != intent["source_digest"] or receipt.get("operation_digest") != intent["digest"] or receipt.get("operation_id") != intent["operation_id"] or receipt.get("source_key") != item["source_key"]:
            return False
        for paragraph in item["document"]["paragraphs"]:
            result = self.sources.read_paragraph(item["source_key"], receipt["version_id"], paragraph["id"], current_read_scopes=grant["read_scopes"], now=now)
            if result["status"] != "available" or result["content_sha256"] != intent["body_hash"] or result["paragraph"] != paragraph:
                return False
        return True

    def execute(self, command_id, *, auth_context, now):
        intent = self._load(command_id)
        if intent is None:
            return {"status": "unavailable"}
        authorization = self._auth(intent["command"], auth_context, now, intent)
        if authorization is None:
            return {"status": "unavailable"}
        _, grant, _ = authorization
        item = intent["command"]["source_item"]
        required(max(instant(item["document"]["published_at"]), instant(item["ingested_at"])) <= instant(now), "source not yet publishable at execution clock")
        with self._tx():
            self._fact(command_id, "publication", "result_unconfirmed", now, grant["revision"])
        try:
            receipt = self.sources.publish_new_once(item, intent["operation_id"], intent["digest"])
        except Exception:
            with self._tx(): self._fact(command_id, "publication", "response_unconfirmed", now, grant["revision"])
            return {"status": "incomplete", "outcome": "publication_unconfirmed"}
        if receipt.get("status") != "published":
            with self._tx(): self._fact(command_id, "publication", "conflict" if receipt.get("status") == "conflict" else "failed", now, grant["revision"])
            return {"status": "conflict"} if receipt.get("status") == "conflict" else {"status": "incomplete", "outcome": "publication_unconfirmed"}
        # Separate linking phase: obtain fresh grant/event authorization again.
        authorization = self._auth(intent["command"], auth_context, now, intent)
        if authorization is None:
            return {"status": "unavailable"}
        _, link_grant, _ = authorization
        if not self._verify_receipt(intent, receipt, link_grant, now):
            return {"status": "unavailable"}
        try:
            with self._tx():
                if not self._phase_clock_visible(intent, now):
                    return {"status": "unavailable"}
                existing = self.db.execute("SELECT 1 FROM publication_links WHERE command_id=?", (command_id,)).fetchone()
                if not existing:
                    self.db.execute("INSERT INTO publication_links VALUES (?,?,?,?)", (command_id, encoded(receipt), now, link_grant["revision"]))
                    self._fact(command_id, "link", "linked", now, link_grant["revision"])
        except Exception:
            with self._tx(): self._fact(command_id, "link", "result_unconfirmed", now, link_grant["revision"])
            return {"status": "incomplete", "outcome": "publication_unconfirmed"}
        return {"status": "publication_linked"}

    def read_command(self, command_id, *, auth_context, now):
        intent = self._load(command_id)
        if intent is None:
            return {"status": "unavailable"}
        authorization = self._auth(intent["command"], auth_context, now, intent)
        if authorization is None:
            return {"status": "unavailable"}
        _, grant, _ = authorization
        row = self.db.execute("SELECT receipt,linked_at FROM publication_links WHERE command_id=?", (command_id,)).fetchone()
        if row:
            if instant(row[1]) > instant(now) or not self._phase_clock_visible(intent, now):
                return {"status": "unavailable"}
            receipt = json.loads(row[0])
            if not self._verify_receipt(intent, receipt, grant, now):
                return {"status": "unavailable"}
            return {"status": "publication_linked", "intent": deepcopy(intent), "receipt": receipt}
        attempted = self.db.execute("SELECT 1 FROM publication_facts WHERE command_id=? AND stage='publication'", (command_id,)).fetchone()
        if not self._phase_clock_visible(intent, now):
            return {"status": "unavailable"}
        if attempted:
            if self.sources.read_current(intent["command"]["source_item"]["source_key"], current_read_scopes=grant["read_scopes"], now=now)["status"] != "available":
                return {"status": "unavailable"}
            return {"status": "incomplete", "outcome": "publication_unconfirmed"}
        return {"status": "intent_recorded", "intent": deepcopy(intent)}
