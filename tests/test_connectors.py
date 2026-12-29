"""Tests for the 19 connectors (universal inbox)."""
from inboxloop.connectors import (CONNECTORS, BY_KIND, connector_by_id,
                                  sample_items, to_task)


def test_nineteen_connectors():
    assert len(CONNECTORS) == 19
    ids = [c[0] for c in CONNECTORS]
    assert len(set(ids)) == 19
    for required in ("gmail", "slack", "notion", "asana", "jira", "github",
                     "linear", "google_calendar", "zoom", "zapier", "ifttt"):
        assert required in ids


def test_connector_lookup():
    c = connector_by_id("gmail")
    assert c["name"] == "Gmail"
    assert c["kind"] == "email"
    assert c["scopes"]
    assert connector_by_id("nope") is None


def test_all_kinds_present():
    assert set(BY_KIND) == {"email", "chat", "task", "calendar", "meeting", "automation"}


def test_sample_items_map_to_tasks():
    for cid, _n, _k, _b, _s in CONNECTORS:
        items = sample_items(cid)
        for item in items:
            task = to_task(item)
            assert task["title"]
            assert task["source"] == cid
            assert task["source_id"]
            assert task["status"] == "inbox"
            assert task["duration_min"] > 0
    # the big sources have several demo items
    assert len(sample_items("gmail")) >= 3
    assert len(sample_items("slack")) >= 3
    assert len(sample_items("jira")) >= 2
