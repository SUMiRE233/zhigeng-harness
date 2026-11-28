"""Offline source-component contracts; no Gold, network or business model."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_core.sources import SourceStore


def fixture(source_id, *, when=None):
    docs = json.loads((ROOT / "fixtures/knowledge-v0.3/source_documents.json").read_text(encoding="utf-8"))["documents"]
    registry = json.loads((ROOT / "fixtures/knowledge-v0.3/trusted_sources.json").read_text(encoding="utf-8"))["sources"]
    doc = next(d for d in docs if d["id"] == source_id)
    return {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": source_id},
            "document": doc, "read_scopes": [doc["project"]], "trusted_source": registry[source_id],
            "ingested_at": when or doc["published_at"]}


NOW = "2026-12-03T12:00:00+08:00"


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "sources.sqlite3"
        self.store = SourceStore(self.path)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def counts(self):
        return {table: self.store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("sources", "versions", "releases", "faults")}

    def current(self, item, scopes=None, now=NOW):
        return self.store.read_current(item["source_key"], current_read_scopes=scopes if scopes is not None else ["A", "B", "common"], now=now)

    def test_same_body_distinct_identity_authority_and_idempotency(self):
        a, b = fixture("A-CHANNEL"), fixture("A-UPLOAD")
        self.assertEqual(a["document"]["content_sha256"], b["document"]["content_sha256"])
        result = self.store.publish_batch([a, b])
        self.assertEqual(result["status"], "published")
        self.assertNotEqual(result["versions"][0]["version_id"], result["versions"][1]["version_id"])
        self.assertEqual(self.current(a)["trusted_source"]["publication_class"], "official")
        self.assertEqual(self.current(b)["trusted_source"]["publication_class"], "unverified")
        before = self.counts()
        retry = self.store.publish_batch([a, b])
        self.assertEqual(retry["status"], "unchanged")
        self.assertEqual(retry["release_id"], result["release_id"])
        self.assertEqual(self.counts(), before)

    def test_retry_ingestion_time_not_part_of_state_but_prevents_stale_overwrite(self):
        item = fixture("A-INTRO")
        first = self.store.publish_batch([item])
        later = deepcopy(item)
        later["ingested_at"] = "2026-11-27T10:00:00+08:00"
        result = self.store.publish_batch([later])
        self.assertEqual(result["status"], "unchanged")
        self.assertEqual(result["release_id"], first["release_id"])
        self.assertEqual(self.current(item)["ingested_at"], item["ingested_at"])
        self.assertEqual(self.counts()["versions"], 1)
        stale = deepcopy(item)
        stale["document"]["title"] = "stale title"
        self.assertEqual(self.store.publish_batch([stale])["status"], "conflict")
        self.assertEqual(self.current(item)["document"]["title"], item["document"]["title"])

    def test_metadata_and_acl_updates_version_one_source_only(self):
        a, b = fixture("A-CHANNEL"), fixture("A-UPLOAD")
        self.store.publish_batch([a, b])
        old = self.current(a)
        other = self.current(b)
        a["read_scopes"] = ["special"]
        a["ingested_at"] = "2026-11-30T12:00:00+08:00"
        self.assertEqual(self.store.publish_batch([a])["status"], "published")
        current = self.current(a, ["A", "special"])
        self.assertNotEqual(old["version_id"], current["version_id"])
        self.assertEqual(old["document"], current["document"])
        a["trusted_source"]["confirmation_status"] = "pending"
        a["ingested_at"] = "2026-11-30T13:00:00+08:00"
        self.assertEqual(self.store.publish_batch([a])["status"], "published")
        self.assertNotEqual(self.current(a, ["A", "special"])["version_id"], current["version_id"])
        self.assertEqual(self.current(b), other)
        row = self.store.connection.execute("SELECT document_json FROM versions WHERE version_id=?", (old["version_id"],)).fetchone()
        self.assertEqual(json.loads(row[0]), old["document"])

    def test_fault_rolls_back_entire_batch_another_connection_and_reopen(self):
        a, b = fixture("A-INTRO"), fixture("B-INTRO")
        self.store.publish_batch([a, b])
        old_a, old_b = self.current(a), self.current(b)
        counts = self.counts()
        with SourceStore(self.path) as observer:
            a["document"]["title"] = "new A"
            b["document"]["title"] = "new B"
            a["ingested_at"] = b["ingested_at"] = "2026-11-27T12:00:00+08:00"
            new = fixture("A-LIMIT-1")
            def fail():
                self.assertEqual(observer.read_current(a["source_key"], current_read_scopes=["A"], now=NOW), old_a)
                self.assertEqual(observer.read_current(b["source_key"], current_read_scopes=["B"], now=NOW), old_b)
                self.assertEqual(observer.connection.execute("SELECT COUNT(*) FROM versions").fetchone()[0], counts["versions"])
                raise RuntimeError("injected before activation")
            result = self.store.publish_batch([a, b, new], before_activate=fail)
            self.assertEqual(result["status"], "failed")
            self.assertNotIn("release_id", result)
            self.assertEqual(self.current(a), old_a)
            self.assertEqual(self.current(new), {"status": "unavailable"})
            self.assertEqual(observer.connection.execute("SELECT COUNT(*) FROM faults").fetchone()[0], 1)
        self.store.close()
        self.store = SourceStore(self.path)
        self.assertEqual(self.current(a), old_a)
        self.assertEqual(self.current(b), old_b)
        row = self.store.connection.execute("SELECT error_type FROM faults WHERE fault_id=?", (result["fault_id"],)).fetchone()
        self.assertEqual(row[0], "RuntimeError")
        self.assertEqual(self.counts()["releases"], counts["releases"])
        success = self.store.publish_batch([a, b, new])
        self.assertEqual(success["status"], "published")
        versions = self.counts()["versions"]
        again = self.store.publish_batch([a, b, new])
        self.assertEqual(again["status"], "unchanged")
        self.assertEqual(again["release_id"], success["release_id"])
        self.assertEqual(self.counts()["versions"], versions)

    def test_revoke_blocks_current_list_and_old_paragraph_without_leaks(self):
        a, b = fixture("A-INTRO"), fixture("B-INTRO")
        self.store.publish_batch([a, b])
        version = self.current(a)["version_id"]
        result = self.store.read_paragraph(a["source_key"], version, "A-INTRO#p1", current_read_scopes=["B"], now=NOW)
        self.assertEqual(result, {"status": "unavailable"})
        self.assertEqual(self.current(a, ["B"]), result)
        listing = self.store.list_current(current_read_scopes=["B"], now=NOW)
        self.assertEqual([s["source_key"] for s in listing["sources"]], [b["source_key"]])
        # Explicit current ACL revocation also blocks a former A-only caller.
        a["read_scopes"] = ["restricted"]
        a["ingested_at"] = "2026-11-27T10:00:00+08:00"
        self.store.publish_batch([a])
        self.assertEqual(self.current(a, ["A"]), result)
        self.assertEqual(self.store.read_paragraph(a["source_key"], version, "A-INTRO#p1", current_read_scopes=["A"], now=NOW), result)
        self.assertEqual(self.store.read_paragraph(a["source_key"], version, "A-INTRO#p1", current_read_scopes=["A"], now="2026-11-21T10:00:00+08:00"), result)
        self.assertEqual(self.current(b, ["B"])["status"], "available")

    def test_history_requires_both_current_and_historical_project_and_acl(self):
        item = fixture("A-INTRO")
        self.store.publish_batch([item])
        old = self.current(item)
        changed = deepcopy(item)
        changed["document"]["project"] = "B"
        changed["read_scopes"] = ["B"]
        changed["ingested_at"] = "2026-11-27T10:00:00+08:00"
        self.store.publish_batch([changed])
        for scopes in (["A"], ["B"]):
            self.assertEqual(self.store.read_paragraph(item["source_key"], old["version_id"], "A-INTRO#p1", current_read_scopes=scopes, now=NOW), {"status": "unavailable"})
        found = self.store.read_paragraph(item["source_key"], old["version_id"], "A-INTRO#p1", current_read_scopes=["A", "B"], now=NOW)
        self.assertEqual(found["paragraph"], item["document"]["paragraphs"][0])
        self.assertEqual(found["content_sha256"], old["document"]["content_sha256"])

    def test_unknown_identity_source_version_and_paragraph_are_generic(self):
        item = fixture("A-INTRO")
        self.store.publish_batch([item])
        version = self.current(item)["version_id"]
        for scopes in (None, [], ["unknown"], [None], "A"):
            self.assertEqual(self.store.read_current(item["source_key"], current_read_scopes=scopes, now=NOW), {"status": "unavailable"})
            self.assertEqual(self.store.read_paragraph(item["source_key"], version, "A-INTRO#p1", current_read_scopes=scopes, now=NOW), {"status": "unavailable"})
        self.assertEqual(self.store.list_current(current_read_scopes=[], now=NOW), {"status": "unavailable"})
        for key, vid, paragraph in (({"namespace": "fixture-v0.3", "upstream_source_id": "unknown"}, version, "A-INTRO#p1"), (item["source_key"], "missing", "A-INTRO#p1"), (item["source_key"], version, "missing")):
            self.assertEqual(self.store.read_paragraph(key, vid, paragraph, current_read_scopes=["A"], now=NOW), {"status": "unavailable"})

    def test_time_gates_published_and_ingested_not_future_effective(self):
        item = fixture("A-LIMIT-1", when="2026-11-28T11:00:00+08:00")
        self.store.publish_batch([item])
        for now in ("2026-11-28T09:59:59+08:00", "2026-11-28T10:30:00+08:00"):
            self.assertEqual(self.current(item, ["A"], now), {"status": "unavailable"})
            self.assertEqual(self.store.list_current(current_read_scopes=["A"], now=now)["sources"], [])
        found = self.current(item, ["A"], "2026-11-28T11:00:00+08:00")
        self.assertEqual(found["status"], "available")
        self.assertEqual(found["document"]["effective_from"], "2026-11-30T00:00:00+08:00")

    def test_publish_scope_not_read_scope_or_body_approval(self):
        item = fixture("A-UPLOAD")
        item["trusted_source"]["authorized_scope"] = ["other-publishing-scope"]
        self.store.publish_batch([item])
        self.assertEqual(self.current(item, ["A"])["trusted_source"]["publication_class"], "unverified")
        self.assertEqual(self.current(item, ["other-publishing-scope"]), {"status": "unavailable"})

    def test_wrong_hash_invalid_times_and_duplicate_paragraphs_rejected_atomically(self):
        for mutation in ("hash", "naive", "before_publication", "effective_naive", "duplicate"):
            with self.subTest(mutation=mutation):
                item = fixture("A-INTRO")
                if mutation == "hash": item["document"]["content_sha256"] = "0" * 64
                if mutation == "naive": item["ingested_at"] = "2026-11-27T12:00:00"
                if mutation == "before_publication": item["ingested_at"] = "2026-11-01T00:00:00+08:00"
                if mutation == "effective_naive": item["document"]["effective_from"] = "2026-11-27T12:00:00"
                if mutation == "duplicate": item["document"]["paragraphs"].append(deepcopy(item["document"]["paragraphs"][0]))
                with self.assertRaises(ValueError): self.store.publish_batch([fixture("B-INTRO"), item])
                self.assertEqual(self.counts()["versions"], 0)

    def test_duplicate_source_batch_rejected_but_namespace_keeps_identity(self):
        item = fixture("A-INTRO")
        with self.assertRaises(ValueError): self.store.publish_batch([item, item])
        other = deepcopy(item)
        other["source_key"]["namespace"] = "other-space"
        self.store.publish_batch([item, other])
        self.assertEqual(self.counts()["sources"], 2)

    def test_same_timestamp_different_state_conflicts_whole_batch(self):
        item = fixture("A-INTRO")
        self.store.publish_batch([item])
        changed = deepcopy(item)
        changed["document"]["title"] = "ambiguous event"
        self.assertEqual(self.store.publish_batch([fixture("B-INTRO"), changed])["status"], "conflict")
        self.assertEqual(self.counts()["sources"], 1)

    def test_versions_cannot_be_modified_or_deleted(self):
        item = fixture("A-INTRO")
        self.store.publish_batch([item])
        for statement in ("UPDATE versions SET document_json='{}'", "DELETE FROM versions"):
            with self.assertRaises(sqlite3.IntegrityError): self.store.connection.execute(statement)
        self.assertEqual(self.current(item)["document"], item["document"])

    def test_unchanged_sources_from_multiple_releases_keep_original_versions(self):
        a, b = fixture("A-INTRO"), fixture("B-INTRO")
        first = self.store.publish_batch([a])
        second = self.store.publish_batch([b])
        result = self.store.publish_batch([a, b])
        self.assertEqual(result["status"], "unchanged")
        self.assertIsNone(result["release_id"])
        self.assertEqual(set(result["release_ids"]), {first["release_id"], second["release_id"]})
        self.assertEqual(self.counts()["releases"], 2)


if __name__ == "__main__":
    unittest.main()
