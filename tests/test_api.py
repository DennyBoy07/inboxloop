"""API + MCP tests (Flask test client, temp DB)."""
import os

import pytest

import app as app_module


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    monkeypatch.setattr(app_module, "DB_PATH", str(db_path))
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json["app"] == "InboxLoop"


def test_create_task_natural_language(client):
    r = client.post("/api/tasks", json={"text": "Call John tomorrow 3pm for 1 hour #sales !high"})
    assert r.status_code == 201
    t = r.json
    assert t["title"] == "Call John"
    assert t["planned_time"] == "15:00"
    assert t["duration_min"] == 60
    assert t["project"] == "sales"
    assert t["priority"] == 1


def test_task_crud_and_history(client):
    r = client.post("/api/tasks", json={"title": "Write report", "duration_min": 45})
    tid = r.json["id"]
    r = client.patch(f"/api/tasks/{tid}", json={"status": "done"})
    assert r.json["status"] == "done"
    r = client.get(f"/api/tasks/{tid}")
    assert any(h["event"].startswith("status") for h in r.json["history"])
    r = client.delete(f"/api/tasks/{tid}")
    assert r.json["deleted"] == tid
    assert client.get(f"/api/tasks/{tid}").status_code == 404


def test_bulk_inbox_zero(client):
    ids = []
    for title in ("a", "b"):
        ids.append(client.post("/api/tasks", json={"title": title}).json["id"])
    r = client.post("/api/tasks/bulk", json={"ids": ids, "action": "complete"})
    assert r.json["count"] == 2
    assert client.get("/api/inbox").json == []


def test_auto_schedule_places_tasks(client):
    client.post("/api/tasks", json={"title": "Deep work", "duration_min": 60, "priority": 1})
    r = client.post("/api/auto-schedule", json={})
    assert len(r.json["placed"]) == 1
    assert r.json["placed"][0]["start_min"] == 540  # 09:00, first free slot


def test_conflict_detection_api(client):
    today = "2026-12-29"
    client.post("/api/events", json={"title": "Standup", "date": today, "start": "09:00", "end": "09:30"})
    client.post("/api/tasks", json={"title": "Overlap", "planned_date": today, "planned_time": "09:15", "duration_min": 30})
    r = client.get(f"/api/conflicts?date={today}")
    assert len(r.json["conflicts"]) == 1


def test_connector_import_two_way_sync(client):
    r = client.post("/api/connectors/gmail", json={"action": "connect"})
    assert r.json["connected"] is True
    r = client.post("/api/connectors/gmail", json={"action": "import"})
    assert r.json["imported"] >= 3
    inbox = client.get("/api/inbox?source=gmail").json
    assert len(inbox) >= 3
    # completing marks the mirrored source item done too
    tid = inbox[0]["id"]
    client.patch(f"/api/tasks/{tid}", json={"status": "done"})
    # re-import must not duplicate
    r = client.post("/api/connectors/gmail", json={"action": "import"})
    assert r.json["imported"] == 0


def test_mcp_tools_list_and_call(client):
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    assert len(r.json["result"]["tools"]) == 19
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                  "params": {"name": "create_task", "arguments": {"text": "MCP task tomorrow 2pm"}}})
    assert r.json["result"]["task"]["title"] == "MCP task"
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                  "params": {"name": "daily_briefing", "arguments": {}}})
    assert "briefing" in r.json["result"]
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                                  "params": {"name": "nope", "arguments": {}}})
    assert "error" in r.json


def test_booking_rejects_double_booking(client):
    today = "2026-12-29"
    r = client.post("/api/bookings", json={"slug": "denny", "name": "Ada", "email": "a@x.com",
                                           "date": today, "start": "10:00", "end": "10:30"})
    assert r.status_code == 201
    r = client.post("/api/bookings", json={"slug": "denny", "name": "Bob", "email": "b@x.com",
                                           "date": today, "start": "10:15", "end": "10:45"})
    assert r.status_code == 409


def test_aki_briefing(client):
    r = client.post("/api/aki", json={"message": "brief my day"})
    assert r.status_code == 200
    assert "day" in r.json["reply"].lower()
    assert r.json["stand_in"] is True


def test_meeting_notes_to_tasks(client):
    r = client.post("/api/meeting-notes", json={
        "title": "Sync",
        "transcript": "Priya: TODO send the budget sheet by Friday.\nAarav: I will review the pricing page tomorrow."})
    assert r.status_code == 201
    assert len(r.json["action_items"]) >= 1
    r = client.post(f"/api/meeting-notes/{r.json['id']}/to-tasks", json={})
    assert len(r.json["created"]) >= 1


def test_pages_render(client):
    for path in ("/", "/integrations", "/rituals", "/stats", "/focus", "/team", "/settings", "/help", "/book/denny"):
        assert client.get(path).status_code == 200, path


def test_recurring_event_expands(client):
    # weekly event created on Mon 21 Dec; it must appear on Mon 28 Dec too
    client.post("/api/events", json={"title": "Weekly sync", "date": "2026-12-21",
                                     "start": "10:00", "end": "10:30", "recurrence": "weekly"})
    r = client.get("/api/events?date=2026-12-28")
    titles = [e["title"] for e in r.json]
    assert "Weekly sync" in titles


def test_connector_import_mode_patch(client):
    r = client.patch("/api/connectors/gmail", json={"import_mode": "unread"})
    assert r.status_code == 200
    assert r.json["import_mode"] == "unread"
    r = client.patch("/api/connectors/gmail", json={"import_mode": "bogus"})
    assert r.status_code == 400


def test_automation_auto_plans_on_import(client):
    client.post("/api/settings", json={"automations": '[{"source": "gmail", "action": "auto_plan_today"}]'})
    client.post("/api/connectors/gmail", json={"action": "connect"})
    client.post("/api/connectors/gmail", json={"action": "import"})
    planned = client.get("/api/tasks?status=planned&source=gmail").json
    assert len(planned) >= 1
