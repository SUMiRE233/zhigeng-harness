from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_core.sources import SourceStore
from byte_core.pending import PendingStore
from byte_core.confirmation import ConfirmationIntake, LocalAuthorizationRegistry
from byte_core.publication import SyntheticPublication, LocalPublicationRegistry

NOW = "2026-12-03T14:00:00+08:00"
AUTH = {"principal_id": "u1", "authenticated": True}


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "publication.sqlite3"
        self.sources = SourceStore(self.path)
        self.pending = PendingStore(self.sources)
        doc = next(d for d in json.loads((ROOT / "fixtures/knowledge-v0.3/source_documents.json").read_text(encoding="utf8"))["documents"] if d["id"] == "A-INTRO")
        trust = json.loads((ROOT / "fixtures/knowledge-v0.3/trusted_sources.json").read_text(encoding="utf8"))["sources"]["A-INTRO"]
        base = {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": "A-INTRO"}, "document": doc, "read_scopes": ["A"], "trusted_source": trust, "ingested_at": doc["published_at"]}
        vid = self.sources.publish_batch([base])["versions"][0]["version_id"]
        issue = {"issue_id": "issue", "owner_id": "u1", "question": "synthetic question", "gap": "synthetic gap", "required_confirmation_scopes": ["A"], "required_read_scopes": ["A"], "evidence_refs": [{"source_key": base["source_key"], "version_id": vid, "paragraph_id": "A-INTRO#p1"}], "created_at": "2026-12-01T12:00:00+08:00"}
        self.pending.create_pending(issue, current_principal_id="u1", current_read_scopes=["A"], now=NOW)
        self.confirm_registry = LocalAuthorizationRegistry()
        self.cg = {"active": True, "read_scopes": ["A"], "confirmation_scopes": ["A"], "valid_from": "2026-11-01T00:00:00Z", "valid_to": None, "revision": "c1"}
        for principal in ("u1", "u2"): self.confirm_registry.set(principal, self.cg)
        self.writer = sqlite3.connect(str(self.path), isolation_level=None)
        self.intake = ConfirmationIntake(self.pending, self.confirm_registry, self.writer)
        self.intake.submit({"event_id": "event", "issue_id": "issue", "statement": "Explicit synthetic statement", "occurred_at": "2026-12-03T11:00:00+08:00"}, auth_context=AUTH, now="2026-12-03T12:00:00+08:00")
        self.registry = LocalPublicationRegistry()
        self.grant = {"active": True, "projects": ["A"], "namespaces": ["synthetic-test"], "read_scopes": ["A"], "grantable_read_scopes": ["A"], "valid_from": "2026-11-01T00:00:00Z", "valid_to": None, "revision": "p1"}
        for principal in ("u1", "u2"): self.registry.set(principal, self.grant)
        self.service = SyntheticPublication(self.sources, self.intake, self.registry)
        self.item = deepcopy(base)
        self.item["source_key"] = {"namespace": "synthetic-test", "upstream_source_id": "supplement"}
        self.item["document"]["published_at"] = "2026-12-03T13:00:00+08:00"
        self.item["ingested_at"] = "2026-12-03T13:00:00+08:00"

    def tearDown(self):
        self.writer.close()
        self.sources.close()
        self.temp.cleanup()

    def command(self, id="cmd"):
        return {"command_id": id, "event_id": "event", "source_item": deepcopy(self.item), "created_at": "2026-12-03T13:00:00+08:00"}

    def prepare(self, cmd=None, auth=AUTH, now=NOW):
        return self.service.prepare_command(cmd or self.command(), auth_context=auth, now=now)

    def execute(self, id="cmd", auth=AUTH, now=NOW):
        return self.service.execute(id, auth_context=auth, now=now)

    def counts(self):
        return {t: self.sources.connection.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("sources", "versions", "releases", "source_operations", "publication_links")}

    def test_atomic_create_only_collision_and_full_request_digest(self):
        first = self.sources.publish_new_once(self.item, "op", "digest")
        before = self.counts()
        again = self.sources.publish_new_once(self.item, "op", "digest")
        self.assertEqual(first["version_id"], again["version_id"])
        self.assertEqual(first["release_id"], again["release_id"])
        self.assertTrue(again["replayed"])
        self.assertEqual(self.counts(), before)
        self.assertEqual(self.sources.publish_new_once(self.item, "op", "other-digest"), {"status": "conflict"})
        self.assertEqual(self.sources.publish_new_once(self.item, "other-op", "digest"), {"status": "conflict"})
        for field in ("read_scopes", "trusted_source", "ingested_at"):
            changed = deepcopy(self.item)
            if field == "read_scopes": changed[field] = ["B"]
            if field == "trusted_source": changed[field]["provenance"] = "changed"
            if field == "ingested_at": changed[field] = "2026-12-03T13:01:00+08:00"
            self.assertEqual(self.sources.publish_new_once(changed, "op", "digest"), {"status": "conflict"})

    def test_existing_hidden_source_and_batch_source_cannot_be_taken_over(self):
        item = deepcopy(self.item)
        item["read_scopes"] = ["restricted"]
        self.sources.publish_batch([item])
        self.prepare()
        before = self.counts()
        self.assertEqual(self.execute(), {"status": "conflict"})
        self.assertEqual(self.counts(), before)

    def test_replay_never_reactivates_original_after_later_update(self):
        old = self.sources.publish_new_once(self.item, "op", "digest")
        changed = deepcopy(self.item)
        changed["document"]["title"] = "later active title"
        changed["ingested_at"] = "2026-12-03T13:30:00+08:00"
        self.sources.publish_batch([changed])
        again = self.sources.publish_new_once(self.item, "op", "digest")
        self.assertEqual(old["version_id"], again["version_id"])
        self.assertEqual(self.sources.read_current(self.item["source_key"], current_read_scopes=["A"], now=NOW)["document"]["title"], "later active title")

    def test_source_fault_rolls_back_receipt_source_version_and_release(self):
        before = self.counts()
        self.sources.connection.executescript("CREATE TRIGGER publication_test_source_fault AFTER INSERT ON source_operations BEGIN SELECT RAISE(ABORT,'fault'); END;")
        self.assertEqual(self.sources.publish_new_once(self.item, "op", "digest")["status"], "failed")
        self.assertEqual(self.counts(), before)
        self.sources.connection.execute("DROP TRIGGER publication_test_source_fault")
        self.assertEqual(self.sources.publish_new_once(self.item, "op", "digest")["status"], "published")

    def test_normal_link_command_retry_collision_and_pending_preserved(self):
        self.assertEqual(self.prepare(), {"status": "intent_recorded"})
        equivalent = self.command()
        equivalent["created_at"] = "2026-12-03T05:00:00Z"
        equivalent["source_item"]["ingested_at"] = "2026-12-03T05:00:00Z"
        self.assertEqual(self.prepare(equivalent), {"status": "intent_recorded"})
        self.assertEqual(self.execute(), {"status": "publication_linked"})
        before = self.counts()
        self.assertEqual(self.execute(), {"status": "publication_linked"})
        self.assertEqual(self.counts(), before)
        self.prepare(self.command("collision"))
        self.assertEqual(self.execute("collision"), {"status": "conflict"})
        self.assertEqual(self.pending.read_pending("issue", current_principal_id="u1", current_read_scopes=["A"], now=NOW)["state"], "pending")

    def test_committed_source_lost_response_and_reopen_recover_same_receipt(self):
        self.prepare()
        original = self.sources.publish_new_once
        def lose(*args):
            result = original(*args)
            self.original_version = result["version_id"]
            raise OSError("synthetic lost response")
        with patch.object(self.sources, "publish_new_once", lose):
            self.assertEqual(self.execute(), {"status": "incomplete", "outcome": "publication_unconfirmed"})
        self.assertEqual(self.counts()["publication_links"], 0)
        before = self.counts()
        self.writer.close()
        self.sources.close()
        self.sources = SourceStore(self.path)
        self.pending = PendingStore(self.sources)
        self.writer = sqlite3.connect(str(self.path), isolation_level=None)
        self.intake = ConfirmationIntake(self.pending, self.confirm_registry, self.writer)
        self.service = SyntheticPublication(self.sources, self.intake, self.registry)
        self.assertEqual(self.execute(), {"status": "publication_linked"})
        receipt = self.service.read_command("cmd", auth_context=AUTH, now=NOW)["receipt"]
        self.assertEqual(receipt["version_id"], self.original_version)
        self.assertEqual(self.counts()["versions"], before["versions"])

    def test_link_failure_retains_source_retries_only_one_link(self):
        self.prepare()
        self.sources.connection.executescript("CREATE TRIGGER publication_test_link_fault AFTER INSERT ON publication_links BEGIN SELECT RAISE(ABORT,'link fault'); END;")
        self.assertEqual(self.execute()["status"], "incomplete")
        self.assertEqual(self.counts()["publication_links"], 0)
        version_count = self.counts()["versions"]
        self.sources.connection.execute("DROP TRIGGER publication_test_link_fault")
        self.assertEqual(self.execute(), {"status": "publication_linked"})
        self.assertEqual(self.counts()["versions"], version_count)

    def test_intent_and_publication_failure_keep_only_committed_phases(self):
        self.sources.connection.executescript("CREATE TRIGGER publication_test_intent_fault AFTER INSERT ON publication_intents BEGIN SELECT RAISE(ABORT,'intent fault'); END;")
        with self.assertRaises(sqlite3.IntegrityError): self.prepare()
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM publication_intents").fetchone()[0], 0)
        self.sources.connection.execute("DROP TRIGGER publication_test_intent_fault")
        self.prepare()
        self.sources.connection.executescript("CREATE TRIGGER publication_test_op_fault AFTER INSERT ON source_operations BEGIN SELECT RAISE(ABORT,'source fault'); END;")
        self.assertEqual(self.execute()["status"], "incomplete")
        self.assertEqual(self.counts()["source_operations"], 0)
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM publication_intents").fetchone()[0], 1)
        self.sources.connection.execute("DROP TRIGGER publication_test_op_fault")
        self.assertEqual(self.execute(), {"status": "publication_linked"})

    def test_no_publish_grant_or_other_actor_and_no_owner_substitution(self):
        self.registry.set("u1", {**self.grant, "active": False})
        self.assertEqual(self.prepare(), {"status": "unavailable"})
        self.registry.set("u1", self.grant)
        original = self.intake.read_event
        with patch.object(self.intake, "read_event", wraps=original) as read:
            self.assertEqual(self.prepare(auth={"principal_id": "u2", "authenticated": True}), {"status": "unavailable"})
            self.assertTrue(all(c.kwargs["auth_context"]["principal_id"] == "u2" for c in read.call_args_list))
        self.registry.set("u1", {**self.grant, "valid_to": NOW})
        self.assertEqual(self.prepare(), {"status": "unavailable"})

    def test_revocation_after_intent_and_after_source_commit_blocks_next_stage(self):
        self.prepare()
        self.registry.set("u1", {**self.grant, "active": False})
        self.assertEqual(self.execute(), {"status": "unavailable"})
        self.assertEqual(self.counts()["source_operations"], 0)
        self.registry.set("u1", self.grant)
        original = self.sources.publish_new_once
        def revoke_after(*args):
            result = original(*args)
            self.registry.set("u1", {**self.grant, "active": False})
            return result
        with patch.object(self.sources, "publish_new_once", revoke_after): self.assertEqual(self.execute(), {"status": "unavailable"})
        self.assertEqual(self.counts()["source_operations"], 1)
        self.assertEqual(self.counts()["publication_links"], 0)
        self.assertEqual(self.service.read_command("cmd", auth_context=AUTH, now=NOW), {"status": "unavailable"})
        self.registry.set("u1", self.grant)
        self.confirm_registry.set("u1", {**self.cg, "read_scopes": []})
        self.assertEqual(self.execute(), {"status": "unavailable"})

    def test_current_source_acl_blocks_recovery_without_reverting_active_version(self):
        self.prepare()
        original = self.sources.publish_new_once
        def lose(*args):
            original(*args)
            raise OSError("lost")
        with patch.object(self.sources, "publish_new_once", lose): self.execute()
        changed = deepcopy(self.item)
        changed["read_scopes"] = ["restricted"]
        changed["ingested_at"] = "2026-12-03T13:30:00+08:00"
        self.sources.publish_batch([changed])
        self.assertEqual(self.execute(), {"status": "unavailable"})
        self.assertEqual(self.counts()["publication_links"], 0)
        self.assertEqual(self.sources.read_current(self.item["source_key"], current_read_scopes=["A"], now=NOW), {"status": "unavailable"})

    def test_fixed_time_invalid_fields_and_grant_boundaries(self):
        for key, value in (("owner", "u1"), ("created_at", "2026-12-03T11:00:00+08:00")):
            command = self.command()
            command[key] = value
            with self.assertRaises(ValueError): self.prepare(command)
        command = self.command()
        command["source_item"]["ingested_at"] = "2026-12-04T13:00:00+08:00"
        self.prepare(command)
        with self.assertRaises(ValueError): self.execute()
        command = self.command("overgrant")
        command["source_item"]["trusted_source"]["authorized_scope"] = ["B"]
        self.assertEqual(self.prepare(command), {"status": "unavailable"})
        changed = self.command()
        changed["source_item"]["trusted_source"]["provenance"] = "changed"
        self.assertEqual(self.prepare(changed), {"status": "conflict"})

    def test_stage_time_future_link_hidden_from_read_execute_and_prepare_retry(self):
        self.prepare(now="2026-12-03T14:00:00+08:00")
        self.execute(now="2026-12-03T15:00:00+08:00")
        before = self.counts()
        facts = self.sources.connection.execute("SELECT * FROM publication_facts ORDER BY id").fetchall()
        early = "2026-12-03T14:30:00+08:00"
        result = self.service.read_command("cmd", auth_context=AUTH, now=early)
        self.assertEqual(result, {"status": "unavailable"})
        self.assertNotIn("receipt", result)
        with patch.object(self.sources, "publish_new_once", wraps=self.sources.publish_new_once) as publish:
            self.assertEqual(self.execute(now=early), {"status": "unavailable"})
            self.assertEqual(publish.call_count, 0)
        self.assertEqual(self.prepare(now=early), {"status": "unavailable"})
        self.assertEqual(self.counts(), before)
        self.assertEqual(self.sources.connection.execute("SELECT * FROM publication_facts ORDER BY id").fetchall(), facts)

    def test_stage_time_equal_instant_different_timezone_and_exact_boundary(self):
        self.prepare()
        self.execute(now="2026-12-03T15:00:00+08:00")
        before = self.counts()
        for now in ("2026-12-03T07:00:00Z", "2026-12-03T15:00:00+08:00"):
            self.assertEqual(self.service.read_command("cmd", auth_context=AUTH, now=now)["status"], "publication_linked")
            self.assertEqual(self.execute(now=now), {"status": "publication_linked"})
        self.assertEqual(self.counts(), before)
        self.assertEqual(self.execute(now="2026-12-03T06:59:59.999999Z"), {"status": "unavailable"})

    def test_stage_time_lost_response_cannot_recover_using_earlier_clock(self):
        self.prepare()
        original = self.sources.publish_new_once
        def lost(*args):
            result = original(*args)
            self.lost_version = result["version_id"]
            raise OSError("synthetic response lost after source commit")
        with patch.object(self.sources, "publish_new_once", lost):
            self.assertEqual(self.execute(now="2026-12-03T15:00:00+08:00")["status"], "incomplete")
        before = self.counts()
        original_intent = self.sources.connection.execute("SELECT payload FROM publication_intents WHERE command_id='cmd'").fetchone()[0]
        early = "2026-12-03T14:30:00+08:00"
        self.assertEqual(self.service.read_command("cmd", auth_context=AUTH, now=early), {"status": "unavailable"})
        with patch.object(self.sources, "publish_new_once", wraps=original) as publish:
            self.assertEqual(self.execute(now=early), {"status": "unavailable"})
            self.assertEqual(publish.call_count, 0)
        self.assertEqual(self.execute(now="2026-12-03T07:00:00+00:00"), {"status": "publication_linked"})
        view = self.service.read_command("cmd", auth_context=AUTH, now="2026-12-03T15:00:00+08:00")
        self.assertEqual(view["receipt"]["version_id"], self.lost_version)
        self.assertEqual(self.counts()["versions"], before["versions"])
        self.assertEqual(self.sources.connection.execute("SELECT payload FROM publication_intents WHERE command_id='cmd'").fetchone()[0], original_intent)

    def test_stage_time_link_failure_reopen_preserves_gate_and_later_recovers(self):
        self.prepare()
        self.sources.connection.executescript("CREATE TRIGGER publication_test_late_link_fault AFTER INSERT ON publication_links BEGIN SELECT RAISE(ABORT,'late link fault'); END;")
        self.assertEqual(self.execute(now="2026-12-03T15:00:00+08:00")["status"], "incomplete")
        self.sources.connection.execute("DROP TRIGGER publication_test_late_link_fault")
        before = self.counts()
        self.writer.close()
        self.sources.close()
        self.sources = SourceStore(self.path)
        self.pending = PendingStore(self.sources)
        self.writer = sqlite3.connect(str(self.path), isolation_level=None)
        self.intake = ConfirmationIntake(self.pending, self.confirm_registry, self.writer)
        self.service = SyntheticPublication(self.sources, self.intake, self.registry)
        with patch.object(self.sources, "publish_new_once", wraps=self.sources.publish_new_once) as publish:
            self.assertEqual(self.execute(now="2026-12-03T14:30:00+08:00"), {"status": "unavailable"})
            self.assertEqual(publish.call_count, 0)
        self.assertEqual(self.execute(now="2026-12-03T16:00:00+08:00"), {"status": "publication_linked"})
        self.assertEqual(self.counts()["versions"], before["versions"])
        self.assertEqual(self.counts()["publication_links"], 1)
        self.assertEqual(self.service.read_command("cmd", auth_context=AUTH, now="2026-12-03T15:30:00+08:00"), {"status": "unavailable"})

    def test_stage_time_failed_publication_fact_also_blocks_backdated_retry(self):
        self.prepare()
        self.sources.connection.executescript("CREATE TRIGGER publication_test_late_source_fault AFTER INSERT ON source_operations BEGIN SELECT RAISE(ABORT,'late source fault'); END;")
        self.assertEqual(self.execute(now="2026-12-03T15:00:00+08:00")["status"], "incomplete")
        self.sources.connection.execute("DROP TRIGGER publication_test_late_source_fault")
        before = self.counts()
        with patch.object(self.sources, "publish_new_once", wraps=self.sources.publish_new_once) as publish:
            self.assertEqual(self.execute(now="2026-12-03T14:30:00+08:00"), {"status": "unavailable"})
            self.assertEqual(publish.call_count, 0)
        self.assertEqual(self.counts(), before)
        self.assertEqual(self.execute(now="2026-12-03T15:00:00+08:00"), {"status": "publication_linked"})


if __name__ == "__main__": unittest.main()
