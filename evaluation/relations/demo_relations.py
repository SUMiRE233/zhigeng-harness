"""Explicit synthetic one-hop relation demo; no automatic discovery or Gold."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_core.sources import SourceStore
from byte_core.relations import RelationStore


def main():
    parser = argparse.ArgumentParser(description="Local relation component demo, explicit assertions only")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to((ROOT / ".coordination/runtime").resolve()):
        raise ValueError("database and full relation evidence must remain in ignored runtime")
    output.mkdir(parents=True, exist_ok=False)
    paths = [ROOT / "fixtures/knowledge-v0.3/source_documents.json", ROOT / "fixtures/knowledge-v0.3/trusted_sources.json"]
    hashes = lambda: {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    before = hashes()
    docs = {d["id"]: d for d in json.loads(paths[0].read_text(encoding="utf-8"))["documents"]}
    trusted = json.loads(paths[1].read_text(encoding="utf-8"))["sources"]
    selected = []
    for id in ("A-INTRO", "A-LIMIT-1", "B-INTRO"):
        doc = deepcopy(docs[id])
        selected.append({"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "document": doc,
                         "read_scopes": [doc["project"]], "trusted_source": trusted[id], "ingested_at": doc["published_at"]})
    events = []
    def record(name, result):
        events.append({"operation": name, "result": deepcopy(result)})
        (output / "operations.json").write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    database = output / "relations.sqlite3"
    with SourceStore(database) as source:
        published = source.publish_batch(selected)
        versions = {v["source_key"]["upstream_source_id"]: v["version_id"] for v in published["versions"]}
        def ref(id):
            return {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "version_id": versions[id], "paragraph_id": id + "#p1"}
        relation = {"relation_id": "synthetic-R1", "from_ref": ref("A-INTRO"), "to_ref": ref("A-LIMIT-1"),
                    "evidence_refs": [ref("A-LIMIT-1"), ref("B-INTRO")], "state": "established", "relation_type": "supplements",
                    "scope": {"project": "A", "industries": None, "regions": ["上海"], "actions": ["申请"]},
                    "valid_from": "2026-11-30T00:00:00+08:00", "valid_to": None, "recorded_at": "2026-11-28T11:00:00+08:00",
                    "required_scopes": ["A"], "rationale": "Explicit synthetic assertion; not a real policy scope or a discovered relation."}
        store = RelationStore(source)
        identity = {"current_read_scopes": ["A", "B"], "now": "2026-11-28T12:00:00+08:00"}
        assert record("register_explicit_R1", store.register_relation(relation, **identity)) == {"status": "stored"}
        assert record("retry_R1", store.register_relation(relation, **identity)) == {"status": "unchanged"}
        changed = deepcopy(relation)
        changed["rationale"] = "different assertion content"
        assert record("same_id_conflict", store.register_relation(changed, **identity)) == {"status": "conflict"}
        pending = deepcopy(relation)
        pending.update(relation_id="synthetic-independent-pending", state="pending", relation_type="conflicts", to_ref=ref("B-INTRO"), evidence_refs=[ref("B-INTRO")], rationale="Independent synthetic pending scenario; no confirmation was performed.")
        assert record("register_independent_pending", store.register_relation(pending, **identity)) == {"status": "stored"}
    with SourceStore(database) as source:
        store = RelationStore(source)
        query = {"project": "A", "industry": "服饰", "region": "上海", "action": "申请"}
        kwargs = {**identity, "query_scope": query, "target_time": "2026-11-29T12:00:00+08:00"}
        expanded = record("reopen_old_seed_future_target", store.expand_one_hop(ref("A-INTRO"), **kwargs))
        assert len(expanded["relations"]) == len(expanded["checks"]) == 1
        assert expanded["relations"][0]["temporal_status"] == "future"
        assert expanded["relations"][0]["to"]["source"]["paragraph"] == docs["A-LIMIT-1"]["paragraphs"][0]
        assert expanded["checks"][0]["needs_confirmation"] is True
        outside = record("out_of_scope", store.expand_one_hop(ref("A-INTRO"), **{**kwargs, "query_scope": {**query, "region": "北京"}}))
        assert outside == {"status": "available", "relations": [], "checks": []}
        not_known = record("future_target_no_early_knowledge", store.expand_one_hop(ref("A-INTRO"), **{**kwargs, "now": "2026-11-28T09:00:00+08:00", "target_time": "2030-01-01T00:00:00Z"}))
        assert not_known == outside
        revoke = deepcopy(next(i for i in selected if i["document"]["id"] == "B-INTRO"))
        revoke["read_scopes"] = ["restricted"]
        revoke["ingested_at"] = "2026-12-02T12:00:00+08:00"
        assert record("revoke_third_evidence_and_pending_target", source.publish_batch([revoke]))["status"] == "published"
        hidden = record("hidden_without_ids_or_counts", store.expand_one_hop(ref("A-INTRO"), **{**kwargs, "now": "2026-12-03T12:00:00+08:00"}))
        assert hidden == outside
    after = hashes()
    assert before == after
    summary = {"scope": "relation_component_test", "operation_count": len(events),
               "registered_relations": sum(e["result"].get("status") == "stored" for e in events),
               "retry_status": events[1]["result"]["status"], "conflict_status": events[2]["result"]["status"],
               "old_seed_relations": len(expanded["relations"]), "old_seed_checks": len(expanded["checks"]),
               "temporal_statuses": [e["temporal_status"] for e in expanded["relations"]],
               "outside_counts": {"relations": len(outside["relations"]), "checks": len(outside["checks"])},
               "after_revoke_counts": {"relations": len(hidden["relations"]), "checks": len(hidden["checks"])},
               "fixtures_unchanged": before == after, "fixture_hashes_before": before, "fixture_hashes_after": after,
               "not_run": ["C01_end_to_end", "automatic_relation_discovery", "real_business_judgment"]}
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
