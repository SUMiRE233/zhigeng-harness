"""Reproducible local source-component demo. No Gold or model calls."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_core.sources import SourceStore


def main():
    parser = argparse.ArgumentParser(description="Local source component demo; database stays a runtime artifact")
    parser.add_argument("--output", type=Path, required=True, help="new directory, preferably .coordination/runtime/T03-demo")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    paths = [ROOT / "fixtures/knowledge-v0.3/source_documents.json", ROOT / "fixtures/knowledge-v0.3/trusted_sources.json"]
    before = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    docs = {d["id"]: d for d in json.loads(paths[0].read_text(encoding="utf-8"))["documents"]}
    trust = json.loads(paths[1].read_text(encoding="utf-8"))["sources"]
    def item(id):
        doc = deepcopy(docs[id])
        return {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "document": doc,
                "read_scopes": [doc["project"]], "trusted_source": deepcopy(trust[id]), "ingested_at": doc["published_at"]}
    operations = []
    def record(name, result):
        operations.append({"operation": name, "result": result})
        (output / "operations.json").write_text(json.dumps(operations, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    now = "2026-12-03T12:00:00+08:00"
    a, b, channel, upload, limit = [item(id) for id in ("A-INTRO", "B-INTRO", "A-CHANNEL", "A-UPLOAD", "A-LIMIT-1")]
    with SourceStore(output / "sources.sqlite3") as store:
        record("initial_explicit_batch", store.publish_batch([a, b]))
        distinct = record("same_body_distinct_sources", store.publish_batch([channel, upload]))
        old_channel = store.read_current(channel["source_key"], current_read_scopes=["A"], now=now)
        old_upload = store.read_current(upload["source_key"], current_read_scopes=["A"], now=now)
        assert old_channel["version_id"] != old_upload["version_id"]
        assert old_channel["document"]["content_sha256"] == old_upload["document"]["content_sha256"]
        record("same_source_retry", store.publish_batch([channel, upload]))
        old_a = store.read_current(a["source_key"], current_read_scopes=["A"], now=now)
        changed = deepcopy(a)
        changed["document"]["title"] += "（临时演示修订）"
        changed["ingested_at"] = "2026-12-01T12:00:00+08:00"
        with SourceStore(output / "sources.sqlite3") as observer:
            def fail():
                observed = observer.read_current(a["source_key"], current_read_scopes=["A"], now=now)
                assert observed == old_a
                record("other_connection_during_uncommitted_batch", observed)
                raise RuntimeError("synthetic injected failure before activation")
            failed = record("injected_failure", store.publish_batch([changed, limit], before_activate=fail))
            assert failed["status"] == "failed"
            assert store.read_current(limit["source_key"], current_read_scopes=["A"], now=now) == {"status": "unavailable"}
        retried = record("retry_success", store.publish_batch([changed, limit]))
        assert retried["status"] == "published"
        record("retry_unchanged", store.publish_batch([changed, limit]))
        channel["read_scopes"] = ["restricted"]
        channel["trusted_source"]["confirmation_status"] = "pending"
        channel["ingested_at"] = "2026-12-02T12:00:00+08:00"
        record("metadata_and_read_acl_update", store.publish_batch([channel]))
        denied = record("old_version_after_revoke", store.read_paragraph(channel["source_key"], old_channel["version_id"], "A-CHANNEL#p1", current_read_scopes=["A"], now=now))
        assert denied == {"status": "unavailable"}
        assert store.read_current(upload["source_key"], current_read_scopes=["A"], now=now) == old_upload
        record("independent_B_read", store.read_current(b["source_key"], current_read_scopes=["B"], now=now))
        record("older_event_rejected", store.publish_batch([a]))
        counts = {table: store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("sources", "versions", "releases", "faults")}
    with SourceStore(output / "sources.sqlite3") as reopened:
        assert reopened.read_current(changed["source_key"], current_read_scopes=["A"], now=now)["document"] == changed["document"]
    after = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    assert before == after
    summary = {"scope": "source_component_test", "operations": len(operations), "counts": counts,
               "same_body_distinct_versions": len({v["version_id"] for v in distinct["versions"]}) == 2,
               "rollback_then_retry": True, "old_version_after_revoke": denied,
               "fixture_hashes_before": before, "fixture_hashes_after": after, "fixtures_unchanged": True,
               "end_to_end_checks": {"C01-C05": "not_run", "C02_history_answer_and_resume": "not_run"},
               "database_notice": "sources.sqlite3 and any journal/WAL/SHM are runtime artifacts; never commit"}
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
