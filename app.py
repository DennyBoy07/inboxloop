"""InboxLoop — free Akiflow clone (universal inbox + time-blocking planner).

Clean-room MIT code. No Akiflow branding, no paid keys, free forever.
Stack: Flask + SQLite, vanilla JS frontend, no build step.

Run:  pip install -r requirements.txt && python app.py   # http://127.0.0.1:5000
Tests: python -m pytest -q
"""
import json
import os
import re
import sqlite3
from datetime import date, datetime, time, timedelta

from flask import Flask, g, jsonify, redirect, render_template, request, url_for

from inboxloop.aki import answer as aki_answer, daily_briefing
from inboxloop.connectors import CONNECTORS, connector_by_id, sample_items, to_task
from inboxloop.mcp_tools import TOOL_NAMES, tool_schema
from inboxloop.nlp import expand_recurrence, parse_natural
from inboxloop.scheduler import (auto_schedule, detect_conflicts,
                                 find_free_slots, magic_replan, slot_progress,
                                 to_minutes)

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "inboxloop.db")
VERSION = "1.0.0"

app = Flask(__name__)
app.config["JSON_SORT_KEYS"] = False


# ---------------------------------------------------------------- db
SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, description TEXT DEFAULT '',
    status TEXT DEFAULT 'inbox',            -- inbox | planned | done
    priority INTEGER,                       -- 1 high, 2 medium, 3 low
    project TEXT DEFAULT '', tags TEXT DEFAULT '',
    planned_date TEXT, planned_time TEXT,   -- YYYY-MM-DD, HH:MM
    duration_min INTEGER DEFAULT 30,
    deadline TEXT, recurrence TEXT DEFAULT '',
    source TEXT DEFAULT '', source_id TEXT DEFAULT '', source_label TEXT DEFAULT '',
    locked_calendar TEXT DEFAULT '',
    created_at TEXT DEFAULT '', updated_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, date TEXT NOT NULL,
    start_min INTEGER NOT NULL, end_min INTEGER NOT NULL,
    calendar TEXT DEFAULT 'Work', color TEXT DEFAULT '#4f46e5',
    location TEXT DEFAULT '', guests TEXT DEFAULT '', visibility TEXT DEFAULT 'busy',
    conference TEXT DEFAULT '', recurrence TEXT DEFAULT '', description TEXT DEFAULT '',
    created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS time_slots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, date TEXT NOT NULL,
    start_min INTEGER NOT NULL, end_min INTEGER NOT NULL,
    project TEXT DEFAULT '', color TEXT DEFAULT '#0ea5e9',
    recurrence TEXT DEFAULT '', locked INTEGER DEFAULT 0,
    task_ids TEXT DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE, color TEXT DEFAULT '#4f46e5',
    folder TEXT DEFAULT '', section TEXT DEFAULT '', description TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS connectors (
    id TEXT PRIMARY KEY, connected INTEGER DEFAULT 0,
    token_present INTEGER DEFAULT 0, last_sync TEXT DEFAULT '',
    import_mode TEXT DEFAULT 'all'
);
CREATE TABLE IF NOT EXISTS inbox_mirror (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    connector TEXT NOT NULL, source_id TEXT NOT NULL, title TEXT NOT NULL,
    done_in_source INTEGER DEFAULT 0, task_id INTEGER,
    UNIQUE(connector, source_id)
);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER, event TEXT NOT NULL, detail TEXT DEFAULT '',
    created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, date TEXT NOT NULL, done INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS rituals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL, date TEXT NOT NULL, items TEXT DEFAULT '[]',
    done INTEGER DEFAULT 0, UNIQUE(kind, date)
);
CREATE TABLE IF NOT EXISTS availability (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT DEFAULT 'denny', weekday INTEGER, start_min INTEGER, end_min INTEGER,
    duration_min INTEGER DEFAULT 30
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL, name TEXT NOT NULL, email TEXT NOT NULL,
    date TEXT NOT NULL, start_min INTEGER NOT NULL, end_min INTEGER NOT NULL,
    created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS focus_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER, started_at TEXT, minutes INTEGER DEFAULT 0, mode TEXT DEFAULT 'focus'
);
CREATE TABLE IF NOT EXISTS meeting_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, transcript TEXT DEFAULT '',
    summary TEXT DEFAULT '', action_items TEXT DEFAULT '[]',
    created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS team_members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, email TEXT DEFAULT '', role TEXT DEFAULT 'member',
    color TEXT DEFAULT '#4f46e5'
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY, value TEXT DEFAULT ''
);
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.executescript(SCHEMA)
        g.db.commit()
    return g.db


@app.teardown_appcontext
def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def row_dict(r):
    return dict(r) if r else None


def rows_dict(rs):
    return [dict(r) for r in rs]


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def get_setting(key, default=""):
    db = get_db()
    r = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else default


def set_setting(key, value):
    db = get_db()
    db.execute("INSERT INTO settings(key,value) VALUES(?,?) "
               "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
    db.commit()


def log_history(task_id, event, detail=""):
    db = get_db()
    db.execute("INSERT INTO history(task_id,event,detail,created_at) VALUES(?,?,?,?)",
               (task_id, event, detail, now_iso()))
    db.commit()


def seed_defaults():
    db = get_db()
    if db.execute("SELECT COUNT(*) c FROM settings").fetchone()["c"] == 0:
        set_setting("work_start", "09:00")
        set_setting("work_end", "18:00")
        set_setting("primary_calendar", "Work")
        set_setting("timezone", "Asia/Kolkata")
        set_setting("dark_mode", "0")
        set_setting("llm_key", "")
        set_setting("booking_slug", "denny")
        set_setting("user_name", "Denny")
        for cid, _name, _kind, _blurb, _scopes in CONNECTORS:
            db.execute("INSERT OR IGNORE INTO connectors(id) VALUES(?)", (cid,))
        for wd in range(0, 5):
            db.execute("INSERT INTO availability(slug,weekday,start_min,end_min) "
                       "VALUES('denny',?,?,?)", (wd, 540, 1080))
        db.execute("INSERT OR IGNORE INTO team_members(name,email,role) VALUES(?,?,?)",
                   ("Denny", "denny@example.com", "admin"))
        db.commit()


@app.before_request
def _seed():
    seed_defaults()


# ---------------------------------------------------------------- helpers
def task_out(t):
    d = dict(t)
    d["tags_list"] = [x for x in (d.get("tags") or "").split(",") if x]
    return d


def parse_time_str(s):
    if not s:
        return None
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def minutes_to_str(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def apply_nlp_to_task(text, base=None):
    """Build a task dict from natural-language text."""
    p = parse_natural(text, base or date.today())
    task = {
        "title": p["title"] or text,
        "description": "",
        "status": "planned" if p["date"] else "inbox",
        "priority": p["priority"],
        "project": p["project"] or "",
        "tags": ",".join(p["tags"]),
        "planned_date": p["date"].isoformat() if p["date"] else None,
        "planned_time": f"{p['time'][0]:02d}:{p['time'][1]:02d}" if p["time"] else None,
        "duration_min": p["duration_min"],
        "deadline": p["deadline"].isoformat() if p["deadline"] else None,
        "recurrence": p["recurrence"] or "",
    }
    return task


def apply_automations(task):
    """AI Workflows: rules like 'Gmail items -> auto-plan today' run on import.
    Rules live in settings key 'automations' as JSON:
    [{"source": "gmail", "action": "auto_plan_today"|"set_priority"|"add_tag", "value": ...}]."""
    try:
        rules = json.loads(get_setting("automations", "[]"))
    except json.JSONDecodeError:
        rules = []
    for rule in rules:
        if rule.get("source") and rule["source"] != task.get("source"):
            continue
        action = rule.get("action")
        if action == "auto_plan_today":
            task["status"] = "planned"
            task["planned_date"] = date.today().isoformat()
        elif action == "set_priority":
            task["priority"] = int(rule.get("value", 2))
        elif action == "add_tag":
            tags = [t for t in (task.get("tags") or "").split(",") if t]
            if rule.get("value") and rule["value"] not in tags:
                tags.append(rule["value"])
            task["tags"] = ",".join(tags)
    return task


def insert_task(db, task):
    cur = db.execute(
        "INSERT INTO tasks(title,description,status,priority,project,tags,"
        "planned_date,planned_time,duration_min,deadline,recurrence,source,"
        "source_id,source_label,locked_calendar,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (task["title"], task.get("description", ""), task.get("status", "inbox"),
         task.get("priority"), task.get("project", ""), task.get("tags", ""),
         task.get("planned_date"), task.get("planned_time"),
         task.get("duration_min", 30), task.get("deadline"),
         task.get("recurrence", ""), task.get("source", ""),
         task.get("source_id", ""), task.get("source_label", ""),
         task.get("locked_calendar", ""), now_iso(), now_iso()))
    db.commit()
    tid = cur.lastrowid
    log_history(tid, "created", task["title"])
    return tid


def work_minutes():
    ws = get_setting("work_start", "09:00")
    we = get_setting("work_end", "18:00")
    return parse_time_str(ws), parse_time_str(we)


def day_blocks(day):
    """All busy blocks (events + planned tasks + slots) for a date as minutes."""
    db = get_db()
    busy = []
    for e in db.execute("SELECT * FROM events WHERE date=?", (day,)):
        busy.append((e["start_min"], e["end_min"]))
    for t in db.execute(
            "SELECT * FROM tasks WHERE planned_date=? AND planned_time IS NOT NULL "
            "AND status!='done'", (day,)):
        s = parse_time_str(t["planned_time"])
        busy.append((s, s + (t["duration_min"] or 30)))
    for s in db.execute("SELECT * FROM time_slots WHERE date=?", (day,)):
        busy.append((s["start_min"], s["end_min"]))
    return sorted(busy)


# ---------------------------------------------------------------- pages
@app.route("/")
def index():
    return render_template("index.html", version=VERSION)


@app.route("/inbox")
def inbox_page():
    return render_template("index.html", version=VERSION)


@app.route("/calendar")
def calendar_page():
    return render_template("index.html", version=VERSION)


@app.route("/integrations")
def integrations_page():
    return render_template("integrations.html", version=VERSION)


@app.route("/rituals")
def rituals_page():
    return render_template("rituals.html", version=VERSION)


@app.route("/stats")
def stats_page():
    return render_template("stats.html", version=VERSION)


@app.route("/focus")
def focus_page():
    return render_template("focus.html", version=VERSION)


@app.route("/team")
def team_page():
    return render_template("team.html", version=VERSION)


@app.route("/settings")
def settings_page():
    return render_template("settings.html", version=VERSION)


@app.route("/help")
def help_page():
    return render_template("help.html", version=VERSION)


@app.route("/book/<slug>")
def booking_page(slug):
    return render_template("booking.html", slug=slug, version=VERSION)


@app.route("/mcp/tools")
def mcp_tools_page():
    return jsonify({"tools": tool_schema(), "transport": "POST /mcp (JSON-RPC 2.0)",
                    "note": "19 tools, matching Akiflow's hosted MCP server actions."})


# ---------------------------------------------------------------- API: tasks
@app.route("/api/tasks", methods=["GET", "POST"])
def api_tasks():
    db = get_db()
    if request.method == "GET":
        q = "SELECT * FROM tasks WHERE 1=1"
        args = []
        if request.args.get("status"):
            q += " AND status=?"; args.append(request.args["status"])
        if request.args.get("date"):
            q += " AND planned_date=?"; args.append(request.args["date"])
        if request.args.get("source"):
            q += " AND source=?"; args.append(request.args["source"])
        if request.args.get("project"):
            q += " AND project=?"; args.append(request.args["project"])
        if request.args.get("search"):
            q += " AND (title LIKE ? OR description LIKE ?)"
            args += [f"%{request.args['search']}%"] * 2
        q += " ORDER BY COALESCE(planned_date,'9999-12-31'), COALESCE(planned_time,'99:99'), priority"
        return jsonify([task_out(t) for t in db.execute(q, args).fetchall()])
    data = request.get_json(force=True)
    if data.get("text"):  # natural-language quick add
        task = apply_nlp_to_task(data["text"])
        task.update({k: v for k, v in data.items()
                     if k in ("description", "project", "priority") and v})
        tid = insert_task(db, task)
    else:
        task = {
            "title": data.get("title", "Untitled task"),
            "description": data.get("description", ""),
            "status": data.get("status", "inbox"),
            "priority": data.get("priority"),
            "project": data.get("project", ""),
            "tags": ",".join(data.get("tags", [])) if isinstance(data.get("tags"), list) else data.get("tags", ""),
            "planned_date": data.get("planned_date"),
            "planned_time": data.get("planned_time"),
            "duration_min": data.get("duration_min", 30),
            "deadline": data.get("deadline"),
            "recurrence": data.get("recurrence", ""),
            "source": data.get("source", ""),
            "source_id": data.get("source_id", ""),
            "source_label": data.get("source_label", ""),
            "locked_calendar": data.get("locked_calendar", ""),
        }
        tid = insert_task(db, task)
    return jsonify(task_out(db.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone())), 201


@app.route("/api/tasks/<int:tid>", methods=["GET", "PATCH", "DELETE"])
def api_task(tid):
    db = get_db()
    t = db.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
    if not t:
        return jsonify({"error": "task not found"}), 404
    if request.method == "GET":
        out = task_out(t)
        out["history"] = rows_dict(db.execute(
            "SELECT * FROM history WHERE task_id=? ORDER BY id DESC", (tid,)).fetchall())
        return jsonify(out)
    if request.method == "DELETE":
        db.execute("DELETE FROM tasks WHERE id=?", (tid,))
        db.execute("DELETE FROM history WHERE task_id=?", (tid,))
        db.commit()
        return jsonify({"deleted": tid})
    data = request.get_json(force=True)
    fields = ["title", "description", "status", "priority", "project", "tags",
              "planned_date", "planned_time", "duration_min", "deadline",
              "recurrence", "source", "source_id", "source_label", "locked_calendar"]
    sets, args = [], []
    for f in fields:
        if f in data:
            if f == "tags" and isinstance(data[f], list):
                data[f] = ",".join(data[f])
            sets.append(f"{f}=?"); args.append(data[f])
    if sets:
        sets.append("updated_at=?"); args.append(now_iso())
        db.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id=?", args + [tid])
        db.commit()
        if "status" in data:
            log_history(tid, f"status -> {data['status']}")
            if data["status"] == "done" and t["source"]:
                # two-way sync: mark the mirrored source item done too
                db.execute("UPDATE inbox_mirror SET done_in_source=1 "
                           "WHERE connector=? AND source_id=?", (t["source"], t["source_id"]))
                db.commit()
        if "planned_date" in data or "planned_time" in data:
            log_history(tid, "planned",
                        f"{data.get('planned_date', t['planned_date'])} "
                        f"{data.get('planned_time', t['planned_time'] or '')}")
    return jsonify(task_out(db.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()))


@app.route("/api/tasks/bulk", methods=["POST"])
def api_tasks_bulk():
    """Inbox Zero bulk actions: complete / snooze / plan / delete many."""
    db = get_db()
    data = request.get_json(force=True)
    ids = data.get("ids", [])
    action = data.get("action")
    if not ids or action not in ("complete", "delete", "snooze", "plan"):
        return jsonify({"error": "ids + action (complete|delete|snooze|plan) required"}), 400
    for tid in ids:
        if action == "complete":
            db.execute("UPDATE tasks SET status='done', updated_at=? WHERE id=?", (now_iso(), tid))
            log_history(tid, "status -> done (bulk)")
        elif action == "delete":
            db.execute("DELETE FROM tasks WHERE id=?", (tid,))
        elif action == "snooze":
            db.execute("UPDATE tasks SET planned_date=?, status='planned', updated_at=? WHERE id=?",
                       (data.get("until"), now_iso(), tid))
            log_history(tid, "snoozed", f"until {data.get('until')}")
        elif action == "plan":
            db.execute("UPDATE tasks SET planned_date=?, planned_time=?, status='planned', updated_at=? WHERE id=?",
                       (data.get("date"), data.get("time"), now_iso(), tid))
            log_history(tid, "planned (bulk)", f"{data.get('date')} {data.get('time') or ''}")
    db.commit()
    return jsonify({"ok": True, "count": len(ids), "action": action})


@app.route("/api/parse", methods=["POST"])
def api_parse():
    data = request.get_json(force=True)
    p = parse_natural(data.get("text", ""))
    out = dict(p)
    out["date"] = p["date"].isoformat() if p["date"] else None
    out["deadline"] = p["deadline"].isoformat() if p["deadline"] else None
    return jsonify(out)


# ---------------------------------------------------------------- API: events
@app.route("/api/events", methods=["GET", "POST"])
def api_events():
    db = get_db()
    if request.method == "GET":
        q = "SELECT * FROM events WHERE 1=1"
        args = []
        if request.args.get("from"):
            q += " AND date>=?"; args.append(request.args["from"])
        if request.args.get("to"):
            q += " AND date<=?"; args.append(request.args["to"])
        if request.args.get("date"):
            q += " AND date=?"; args.append(request.args["date"])
        q += " ORDER BY date, start_min"
        out = rows_dict(db.execute(q, args).fetchall())
        # Expand recurring events into virtual occurrences for a single-day query.
        if request.args.get("date") and not request.args.get("from"):
            day = date.fromisoformat(request.args["date"])
            for e in db.execute("SELECT * FROM events WHERE recurrence!='' AND date<?",
                                (request.args["date"],)).fetchall():
                base = date.fromisoformat(e["date"])
                occ = expand_recurrence(base, e["recurrence"], 52)
                if day in occ:
                    d = dict(e)
                    d["date"] = request.args["date"]
                    d["recurring_from"] = e["date"]
                    out.append(d)
            out.sort(key=lambda x: x["start_min"])
        return jsonify(out)
    data = request.get_json(force=True)
    start = parse_time_str(data["start"]) if ":" in str(data.get("start", "")) else int(data["start"])
    end = parse_time_str(data["end"]) if ":" in str(data.get("end", "")) else int(data["end"])
    cur = db.execute(
        "INSERT INTO events(title,date,start_min,end_min,calendar,color,location,"
        "guests,visibility,conference,recurrence,description,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (data["title"], data["date"], start, end, data.get("calendar", get_setting("primary_calendar", "Work")),
         data.get("color", "#4f46e5"), data.get("location", ""), data.get("guests", ""),
         data.get("visibility", "busy"), data.get("conference", ""),
         data.get("recurrence", ""), data.get("description", ""), now_iso()))
    db.commit()
    return jsonify(row_dict(db.execute("SELECT * FROM events WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.route("/api/events/<int:eid>", methods=["PATCH", "DELETE"])
def api_event(eid):
    db = get_db()
    if request.method == "DELETE":
        db.execute("DELETE FROM events WHERE id=?", (eid,))
        db.commit()
        return jsonify({"deleted": eid})
    data = request.get_json(force=True)
    fields = ["title", "date", "calendar", "color", "location", "guests",
              "visibility", "conference", "recurrence", "description"]
    sets, args = [], []
    for f in fields:
        if f in data:
            sets.append(f"{f}=?"); args.append(data[f])
    if "start" in data:
        sets.append("start_min=?")
        args.append(parse_time_str(data["start"]) if ":" in str(data["start"]) else int(data["start"]))
    if "end" in data:
        sets.append("end_min=?")
        args.append(parse_time_str(data["end"]) if ":" in str(data["end"]) else int(data["end"]))
    if sets:
        db.execute(f"UPDATE events SET {', '.join(sets)} WHERE id=?", args + [eid])
        db.commit()
    return jsonify(row_dict(db.execute("SELECT * FROM events WHERE id=?", (eid,)).fetchone()))


@app.route("/api/conflicts", methods=["GET"])
def api_conflicts():
    day = request.args.get("date", date.today().isoformat())
    db = get_db()
    blocks = []
    for e in db.execute("SELECT * FROM events WHERE date=?", (day,)):
        blocks.append({"kind": "event", "id": e["id"], "title": e["title"],
                       "start_min": e["start_min"], "end_min": e["end_min"]})
    for t in db.execute("SELECT * FROM tasks WHERE planned_date=? AND planned_time IS NOT NULL AND status!='done'", (day,)):
        s = parse_time_str(t["planned_time"])
        blocks.append({"kind": "task", "id": t["id"], "title": t["title"],
                       "start_min": s, "end_min": s + (t["duration_min"] or 30)})
    pairs = detect_conflicts(blocks)
    return jsonify({"date": day, "conflicts": [
        {"a": a, "b": b} for a, b in pairs]})


# ---------------------------------------------------------------- API: time slots
@app.route("/api/time-slots", methods=["GET", "POST"])
def api_slots():
    db = get_db()
    if request.method == "GET":
        q = "SELECT * FROM time_slots WHERE 1=1"
        args = []
        if request.args.get("date"):
            q += " AND date=?"; args.append(request.args["date"])
        q += " ORDER BY date, start_min"
        out = []
        for s in db.execute(q, args).fetchall():
            d = dict(s)
            tids = json.loads(d.get("task_ids") or "[]")
            tasks = [task_out(t) for t in db.execute(
                f"SELECT * FROM tasks WHERE id IN ({','.join('?' * len(tids))})", tids).fetchall()] if tids else []
            d["tasks"] = tasks
            d["progress"] = slot_progress(tasks)
            out.append(d)
        return jsonify(out)
    data = request.get_json(force=True)
    start = parse_time_str(data["start"]) if ":" in str(data.get("start", "")) else int(data["start"])
    end = parse_time_str(data["end"]) if ":" in str(data.get("end", "")) else int(data["end"])
    cur = db.execute(
        "INSERT INTO time_slots(title,date,start_min,end_min,project,color,recurrence,locked,task_ids) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (data["title"], data["date"], start, end, data.get("project", ""),
         data.get("color", "#0ea5e9"), data.get("recurrence", ""),
         1 if data.get("locked") else 0, json.dumps(data.get("task_ids", []))))
    db.commit()
    return jsonify(row_dict(db.execute("SELECT * FROM time_slots WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.route("/api/time-slots/<int:sid>", methods=["PATCH", "DELETE"])
def api_slot(sid):
    db = get_db()
    if request.method == "DELETE":
        db.execute("DELETE FROM time_slots WHERE id=?", (sid,))
        db.commit()
        return jsonify({"deleted": sid})
    data = request.get_json(force=True)
    fields = ["title", "date", "project", "color", "recurrence", "locked"]
    sets, args = [], []
    for f in fields:
        if f in data:
            sets.append(f"{f}=?"); args.append(data[f])
    if "start" in data:
        sets.append("start_min=?")
        args.append(parse_time_str(data["start"]) if ":" in str(data["start"]) else int(data["start"]))
    if "end" in data:
        sets.append("end_min=?")
        args.append(parse_time_str(data["end"]) if ":" in str(data["end"]) else int(data["end"]))
    if "task_ids" in data:
        sets.append("task_ids=?"); args.append(json.dumps(data["task_ids"]))
    if sets:
        db.execute(f"UPDATE time_slots SET {', '.join(sets)} WHERE id=?", args + [sid])
        db.commit()
    return jsonify(row_dict(db.execute("SELECT * FROM time_slots WHERE id=?", (sid,)).fetchone()))


# ---------------------------------------------------------------- API: auto-schedule + magic replan
@app.route("/api/auto-schedule", methods=["POST"])
def api_auto_schedule():
    db = get_db()
    data = request.get_json(force=True) or {}
    day = data.get("date", date.today().isoformat())
    ws, we = work_minutes()
    busy = day_blocks(day)
    tasks = [task_out(t) for t in db.execute(
        "SELECT * FROM tasks WHERE status IN ('inbox','planned') "
        "AND (planned_date IS NULL OR planned_date=?) AND planned_time IS NULL", (day,)).fetchall()]
    tasks = [{**t, "deadline": date.fromisoformat(t["deadline"]) if t.get("deadline") else None} for t in tasks]
    placements = auto_schedule(tasks, busy, ws, we)
    placed, unplaced = [], []
    for p in placements:
        db.execute("UPDATE tasks SET planned_date=?, planned_time=?, status='planned', updated_at=? WHERE id=?",
                   (day, minutes_to_str(p["start_min"]), now_iso(), p["task_id"]))
        placed.append(p)
    placed_ids = {p["task_id"] for p in placements}
    for t in tasks:
        if t["id"] not in placed_ids:
            unplaced.append(t["id"])
    db.commit()
    return jsonify({"date": day, "placed": placed, "unplaced": unplaced})


@app.route("/api/magic-replan", methods=["POST"])
def api_magic_replan():
    """Akiflow magic button: move undone past blocks to next free slots."""
    db = get_db()
    data = request.get_json(force=True) or {}
    today = date.today().isoformat()
    target = data.get("date", today)
    ws, we = work_minutes()
    undone = []
    for t in db.execute(
            "SELECT * FROM tasks WHERE status IN ('inbox','planned') AND planned_date IS NOT NULL "
            "AND planned_date<? AND planned_time IS NOT NULL", (target,)).fetchall():
        s = parse_time_str(t["planned_time"])
        undone.append({"task_id": t["id"], "title": t["title"],
                       "start_min": s, "end_min": s + (t["duration_min"] or 30),
                       "priority": t["priority"],
                       "deadline": date.fromisoformat(t["deadline"]) if t["deadline"] else None})
    busy = day_blocks(target)
    placements = magic_replan(undone, busy, ws, we)
    for p in placements:
        db.execute("UPDATE tasks SET planned_date=?, planned_time=?, status='planned', updated_at=? WHERE id=?",
                   (target, minutes_to_str(p["start_min"]), now_iso(), p["task_id"]))
        log_history(p["task_id"], "magic replan", f"moved to {target} {minutes_to_str(p['start_min'])}")
    db.commit()
    return jsonify({"date": target, "moved": placements, "count": len(placements)})


# ---------------------------------------------------------------- API: projects
@app.route("/api/projects", methods=["GET", "POST"])
def api_projects():
    db = get_db()
    if request.method == "GET":
        out = []
        for p in db.execute("SELECT * FROM projects ORDER BY name").fetchall():
            d = dict(p)
            d["task_count"] = db.execute("SELECT COUNT(*) c FROM tasks WHERE project=?", (p["name"],)).fetchone()["c"]
            d["done_count"] = db.execute("SELECT COUNT(*) c FROM tasks WHERE project=? AND status='done'", (p["name"],)).fetchone()["c"]
            out.append(d)
        return jsonify(out)
    data = request.get_json(force=True)
    cur = db.execute("INSERT INTO projects(name,color,folder,section,description) VALUES(?,?,?,?,?)",
                     (data["name"], data.get("color", "#4f46e5"), data.get("folder", ""),
                      data.get("section", ""), data.get("description", "")))
    db.commit()
    return jsonify(row_dict(db.execute("SELECT * FROM projects WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.route("/api/projects/<int:pid>", methods=["PATCH", "DELETE"])
def api_project(pid):
    db = get_db()
    if request.method == "DELETE":
        db.execute("DELETE FROM projects WHERE id=?", (pid,))
        db.commit()
        return jsonify({"deleted": pid})
    data = request.get_json(force=True)
    sets, args = [], []
    for f in ("name", "color", "folder", "section", "description"):
        if f in data:
            sets.append(f"{f}=?"); args.append(data[f])
    if sets:
        db.execute(f"UPDATE projects SET {', '.join(sets)} WHERE id=?", args + [pid])
        db.commit()
    return jsonify(row_dict(db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()))


# ---------------------------------------------------------------- API: connectors + inbox
@app.route("/api/connectors", methods=["GET"])
def api_connectors():
    db = get_db()
    out = []
    for cid, name, kind, blurb, scopes in CONNECTORS:
        row = db.execute("SELECT * FROM connectors WHERE id=?", (cid,)).fetchone()
        inbox_n = db.execute("SELECT COUNT(*) c FROM tasks WHERE source=? AND status='inbox'", (cid,)).fetchone()["c"]
        out.append({"id": cid, "name": name, "kind": kind, "blurb": blurb, "scopes": scopes,
                    "connected": bool(row["connected"]) if row else False,
                    "token_present": bool(row["token_present"]) if row else False,
                    "last_sync": row["last_sync"] if row else "",
                    "import_mode": row["import_mode"] if row else "all",
                    "inbox_items": inbox_n})
    return jsonify(out)


@app.route("/api/connectors/<cid>", methods=["POST", "PATCH"])
def api_connector_action(cid):
    """connect / disconnect / import / sync a connector; PATCH sets import_mode."""
    db = get_db()
    c = connector_by_id(cid)
    if not c:
        return jsonify({"error": "unknown connector"}), 404
    if request.method == "PATCH":
        data = request.get_json(force=True) or {}
        if "import_mode" in data and data["import_mode"] in ("all", "assigned", "unread"):
            db.execute("UPDATE connectors SET import_mode=? WHERE id=?", (data["import_mode"], cid))
            db.commit()
            return jsonify({"id": cid, "import_mode": data["import_mode"]})
        return jsonify({"error": "import_mode must be all|assigned|unread"}), 400
    data = request.get_json(force=True) or {}
    action = data.get("action", "connect")
    if action == "connect":
        db.execute("UPDATE connectors SET connected=1, token_present=?, last_sync=? WHERE id=?",
                   (1 if data.get("token") else 0, now_iso(), cid))
        db.commit()
        return jsonify({"id": cid, "connected": True,
                        "note": "Demo connection — no live OAuth. Paste your own token (BYOK) to enable live sync."})
    if action == "disconnect":
        db.execute("UPDATE connectors SET connected=0, token_present=0 WHERE id=?", (cid,))
        db.commit()
        return jsonify({"id": cid, "connected": False})
    if action in ("import", "sync"):
        items = sample_items(cid)
        created = 0
        for item in items:
            existing = db.execute("SELECT id FROM inbox_mirror WHERE connector=? AND source_id=?",
                                  (cid, item["source_id"])).fetchone()
            if existing:
                continue
            task = apply_automations(to_task(item))
            tid = insert_task(db, task)
            db.execute("INSERT INTO inbox_mirror(connector,source_id,title,task_id) VALUES(?,?,?,?)",
                       (cid, item["source_id"], item["title"], tid))
            created += 1
        db.execute("UPDATE connectors SET last_sync=? WHERE id=?", (now_iso(), cid))
        db.commit()
        return jsonify({"id": cid, "imported": created, "total": len(items)})
    return jsonify({"error": "unknown action"}), 400


@app.route("/api/inbox", methods=["GET"])
def api_inbox():
    db = get_db()
    q = "SELECT * FROM tasks WHERE status='inbox'"
    args = []
    if request.args.get("source"):
        q += " AND source=?"; args.append(request.args["source"])
    q += " ORDER BY priority, created_at DESC"
    return jsonify([task_out(t) for t in db.execute(q, args).fetchall()])


# ---------------------------------------------------------------- API: goals, rituals, stats, focus
@app.route("/api/goals", methods=["GET", "POST"])
def api_goals():
    db = get_db()
    if request.method == "GET":
        day = request.args.get("date", date.today().isoformat())
        return jsonify(rows_dict(db.execute("SELECT * FROM goals WHERE date=? ORDER BY id", (day,)).fetchall()))
    data = request.get_json(force=True)
    cur = db.execute("INSERT INTO goals(title,date) VALUES(?,?)",
                     (data["title"], data.get("date", date.today().isoformat())))
    db.commit()
    return jsonify(row_dict(db.execute("SELECT * FROM goals WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.route("/api/goals/<int:gid>", methods=["PATCH", "DELETE"])
def api_goal(gid):
    db = get_db()
    if request.method == "DELETE":
        db.execute("DELETE FROM goals WHERE id=?", (gid,))
        db.commit()
        return jsonify({"deleted": gid})
    data = request.get_json(force=True)
    if "done" in data:
        db.execute("UPDATE goals SET done=? WHERE id=?", (1 if data["done"] else 0, gid))
        db.commit()
    return jsonify(row_dict(db.execute("SELECT * FROM goals WHERE id=?", (gid,)).fetchone()))


@app.route("/api/rituals/<kind>", methods=["GET", "POST"])
def api_ritual(kind):
    """Daily Planning / Daily Shutdown rituals."""
    db = get_db()
    if kind not in ("planning", "shutdown"):
        return jsonify({"error": "kind must be planning|shutdown"}), 400
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    if request.method == "GET":
        row = db.execute("SELECT * FROM rituals WHERE kind=? AND date=?", (kind, today)).fetchone()
        return jsonify(row_dict(row) if row else {"kind": kind, "date": today, "items": [], "done": 0})
    data = request.get_json(force=True) or {}
    items = data.get("items")
    if items is None:
        if kind == "planning":
            y_done = db.execute("SELECT COUNT(*) c FROM tasks WHERE planned_date=? AND status='done'", (yesterday,)).fetchone()["c"]
            y_open = db.execute("SELECT COUNT(*) c FROM tasks WHERE planned_date=? AND status!='done'", (yesterday,)).fetchone()["c"]
            items = [
                {"label": f"Review yesterday: {y_done} done, {y_open} left open", "checked": False},
                {"label": "Pick your top 3 goals for today", "checked": False},
                {"label": "Auto-schedule the day (drag tasks onto the calendar)", "checked": False},
                {"label": "Clear the inbox to zero", "checked": False},
            ]
        else:
            t_done = db.execute("SELECT COUNT(*) c FROM tasks WHERE planned_date=? AND status='done'", (today,)).fetchone()["c"]
            t_open = db.execute("SELECT COUNT(*) c FROM tasks WHERE planned_date=? AND status!='done'", (today,)).fetchone()["c"]
            items = [
                {"label": f"Review today: {t_done} done, {t_open} left open", "checked": False},
                {"label": "Replan undone tasks (Magic button) or snooze them", "checked": False},
                {"label": "Write tomorrow's top 3", "checked": False},
                {"label": "Shut down — inbox zero, calendar set", "checked": False},
            ]
    db.execute("INSERT INTO rituals(kind,date,items,done) VALUES(?,?,?,?) "
               "ON CONFLICT(kind,date) DO UPDATE SET items=excluded.items, done=excluded.done",
               (kind, today, json.dumps(items), 1 if data.get("done") else 0))
    db.commit()
    row = db.execute("SELECT * FROM rituals WHERE kind=? AND date=?", (kind, today)).fetchone()
    out = row_dict(row)
    out["items"] = json.loads(out["items"])
    return jsonify(out)


@app.route("/api/stats", methods=["GET"])
def api_stats():
    db = get_db()
    days = int(request.args.get("days", 7))
    today = date.today()
    per_day = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        done = db.execute("SELECT COUNT(*) c FROM tasks WHERE planned_date=? AND status='done'", (d,)).fetchone()["c"]
        total = db.execute("SELECT COUNT(*) c FROM tasks WHERE planned_date=?", (d,)).fetchone()["c"]
        mins = db.execute("SELECT COALESCE(SUM(minutes),0) s FROM focus_sessions WHERE started_at LIKE ?", (d + "%",)).fetchone()["s"]
        per_day.append({"date": d, "done": done, "planned": total, "focus_min": mins})
    by_project = rows_dict(db.execute(
        "SELECT project, COUNT(*) total, SUM(CASE WHEN status='done' THEN 1 ELSE 0 END) done "
        "FROM tasks WHERE project!='' GROUP BY project ORDER BY total DESC"))
    total_tasks = db.execute("SELECT COUNT(*) c FROM tasks").fetchone()["c"]
    done_tasks = db.execute("SELECT COUNT(*) c FROM tasks WHERE status='done'").fetchone()["c"]
    inbox_n = db.execute("SELECT COUNT(*) c FROM tasks WHERE status='inbox'").fetchone()["c"]
    focus_total = db.execute("SELECT COALESCE(SUM(minutes),0) s FROM focus_sessions").fetchone()["s"]
    return jsonify({"days": per_day, "by_project": by_project,
                    "totals": {"tasks": total_tasks, "done": done_tasks,
                               "inbox": inbox_n, "focus_min_total": focus_total,
                               "completion_pct": round(100 * done_tasks / total_tasks) if total_tasks else 0}})


@app.route("/api/focus", methods=["GET", "POST"])
def api_focus():
    db = get_db()
    if request.method == "GET":
        return jsonify(rows_dict(db.execute("SELECT * FROM focus_sessions ORDER BY id DESC LIMIT 20").fetchall()))
    data = request.get_json(force=True)
    cur = db.execute("INSERT INTO focus_sessions(task_id,started_at,minutes,mode) VALUES(?,?,?,?)",
                     (data.get("task_id"), data.get("started_at", now_iso()),
                      data.get("minutes", 0), data.get("mode", "focus")))
    db.commit()
    return jsonify(row_dict(db.execute("SELECT * FROM focus_sessions WHERE id=?", (cur.lastrowid,)).fetchone())), 201


# ---------------------------------------------------------------- API: availability + booking
@app.route("/api/availability", methods=["GET", "POST"])
def api_availability():
    db = get_db()
    slug = get_setting("booking_slug", "denny")
    if request.method == "GET":
        return jsonify(rows_dict(db.execute("SELECT * FROM availability WHERE slug=? ORDER BY weekday", (slug,)).fetchall()))
    data = request.get_json(force=True)
    db.execute("DELETE FROM availability WHERE slug=?", (slug,))
    for slot in data.get("slots", []):
        db.execute("INSERT INTO availability(slug,weekday,start_min,end_min,duration_min) VALUES(?,?,?,?,?)",
                   (slug, slot["weekday"],
                    parse_time_str(slot["start"]) if ":" in str(slot["start"]) else int(slot["start"]),
                    parse_time_str(slot["end"]) if ":" in str(slot["end"]) else int(slot["end"]),
                    slot.get("duration_min", 30)))
    db.commit()
    return jsonify({"ok": True})


@app.route("/api/availability/<slug>/slots", methods=["GET"])
def api_public_slots(slug):
    """Free slots for a public booking page on a given date."""
    day = request.args.get("date", date.today().isoformat())
    d = date.fromisoformat(day)
    db = get_db()
    slots = db.execute("SELECT * FROM availability WHERE slug=? AND weekday=?", (slug, d.weekday())).fetchall()
    busy = day_blocks(day)
    ws, we = work_minutes()
    out = []
    for s in slots:
        dur = s["duration_min"] or 30
        for start in range(s["start_min"], s["end_min"] - dur + 1, dur):
            end = start + dur
            if not any(start < be and bs < end for bs, be in busy):
                out.append({"start": minutes_to_str(start), "end": minutes_to_str(end)})
    return jsonify({"slug": slug, "date": day, "slots": out})


@app.route("/api/bookings", methods=["GET", "POST"])
def api_bookings():
    db = get_db()
    if request.method == "GET":
        return jsonify(rows_dict(db.execute("SELECT * FROM bookings ORDER BY date DESC, start_min").fetchall()))
    data = request.get_json(force=True)
    slug = data.get("slug", get_setting("booking_slug", "denny"))
    day = data["date"]
    start = parse_time_str(data["start"]) if ":" in str(data["start"]) else int(data["start"])
    end = parse_time_str(data["end"]) if ":" in str(data["end"]) else int(data["end"])
    busy = day_blocks(day)
    if any(start < be and bs < end for bs, be in busy):
        return jsonify({"error": "That slot is already booked — pick another one."}), 409
    cur = db.execute("INSERT INTO bookings(slug,name,email,date,start_min,end_min,created_at) VALUES(?,?,?,?,?,?,?)",
                     (slug, data["name"], data["email"], day, start, end, now_iso()))
    db.execute("INSERT INTO events(title,date,start_min,end_min,calendar,color,description,created_at) "
               "VALUES(?,?,?,?,?,?,?,?)",
               (f"Booking: {data['name']}", day, start, end, "Work", "#059669",
                f"Booked via {slug} link by {data['email']}", now_iso()))
    db.commit()
    return jsonify(row_dict(db.execute("SELECT * FROM bookings WHERE id=?", (cur.lastrowid,)).fetchone())), 201


# ---------------------------------------------------------------- API: Aki + meeting notes
@app.route("/api/aki", methods=["POST"])
def api_aki():
    db = get_db()
    data = request.get_json(force=True)
    tasks = [task_out(t) for t in db.execute("SELECT * FROM tasks").fetchall()]
    events = rows_dict(db.execute("SELECT * FROM events WHERE date=?", (date.today().isoformat(),)).fetchall())
    goals = rows_dict(db.execute("SELECT * FROM goals WHERE date=?", (date.today().isoformat(),)).fetchall())
    reply = aki_answer(data.get("message", ""), {"tasks": tasks, "events": events, "goals": goals})
    return jsonify({"reply": reply, "stand_in": True,
                    "note": "Aki here is a local rule-based stand-in. Add your own LLM key in Settings for a live assistant."})


@app.route("/api/meeting-notes", methods=["GET", "POST"])
def api_meeting_notes():
    """Meeting Assistant stand-in: paste a transcript -> summary + action items.
    Akiflow's $19/mo add-on joins live calls; a live bot join is a BYOK slot.
    This local version works from a pasted transcript."""
    db = get_db()
    if request.method == "GET":
        return jsonify(rows_dict(db.execute("SELECT * FROM meeting_notes ORDER BY id DESC").fetchall()))
    data = request.get_json(force=True)
    transcript = data.get("transcript", "")
    title = data.get("title", "Meeting notes")
    actions = []
    for line in transcript.splitlines():
        line = line.strip()
        if not line:
            continue
        low = line.lower()
        if re.search(r"\b(todo|action|will|should|need to|let's|lets)\b", low) and len(line) > 12:
            actions.append(re.sub(r"^[^:]*:\s*", "", line))
    sentences = [s.strip() for s in re.split(r"[.\n]", transcript) if len(s.strip()) > 25]
    summary = " ".join(sentences[:3]) if sentences else "No summary could be extracted."
    cur = db.execute("INSERT INTO meeting_notes(title,transcript,summary,action_items,created_at) VALUES(?,?,?,?,?)",
                     (title, transcript, summary, json.dumps(actions[:10]), now_iso()))
    db.commit()
    note = row_dict(db.execute("SELECT * FROM meeting_notes WHERE id=?", (cur.lastrowid,)).fetchone())
    note["action_items"] = json.loads(note["action_items"])
    return jsonify(note), 201


@app.route("/api/meeting-notes/<int:nid>/to-tasks", methods=["POST"])
def api_meeting_to_tasks(nid):
    db = get_db()
    note = db.execute("SELECT * FROM meeting_notes WHERE id=?", (nid,)).fetchone()
    if not note:
        return jsonify({"error": "not found"}), 404
    created = []
    for item in json.loads(note["action_items"]):
        tid = insert_task(db, {"title": item, "description": f"From meeting: {note['title']}",
                               "status": "inbox", "duration_min": 30})
        created.append(tid)
    return jsonify({"created": created})


# ---------------------------------------------------------------- API: team, settings, export/import, demo
@app.route("/api/team", methods=["GET", "POST"])
def api_team():
    db = get_db()
    if request.method == "GET":
        members = rows_dict(db.execute("SELECT * FROM team_members ORDER BY id").fetchall())
        for m in members:
            m["tasks_today"] = 0
        return jsonify({"members": members, "billing": "$0 — always free",
                        "note": "Team billing in Akiflow is custom-priced; InboxLoop teams are free."})
    data = request.get_json(force=True)
    cur = db.execute("INSERT INTO team_members(name,email,role,color) VALUES(?,?,?,?)",
                     (data["name"], data.get("email", ""), data.get("role", "member"),
                      data.get("color", "#4f46e5")))
    db.commit()
    return jsonify(row_dict(db.execute("SELECT * FROM team_members WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.route("/api/settings", methods=["GET", "POST"])
def api_settings():
    db = get_db()
    if request.method == "GET":
        out = {r["key"]: r["value"] for r in db.execute("SELECT * FROM settings").fetchall()}
        out["llm_key"] = "***" if out.get("llm_key") else ""
        return jsonify(out)
    data = request.get_json(force=True)
    for k, v in data.items():
        if k == "llm_key" and v == "***":
            continue
        set_setting(k, str(v))
    return jsonify({"ok": True})


@app.route("/api/export", methods=["GET"])
def api_export():
    db = get_db()
    return jsonify({
        "app": "InboxLoop", "version": VERSION,
        "tasks": rows_dict(db.execute("SELECT * FROM tasks").fetchall()),
        "events": rows_dict(db.execute("SELECT * FROM events").fetchall()),
        "time_slots": rows_dict(db.execute("SELECT * FROM time_slots").fetchall()),
        "projects": rows_dict(db.execute("SELECT * FROM projects").fetchall()),
        "goals": rows_dict(db.execute("SELECT * FROM goals").fetchall()),
    })


@app.route("/api/demo", methods=["POST"])
def api_demo():
    db = get_db()
    if db.execute("SELECT COUNT(*) c FROM tasks").fetchone()["c"] > 0:
        return jsonify({"ok": True, "note": "Demo data already present."})
    today = date.today()
    for name, color in [("Launch", "#4f46e5"), ("Sales", "#059669"), ("Personal", "#d97706")]:
        db.execute("INSERT OR IGNORE INTO projects(name,color) VALUES(?,?)", (name, color))
    demo_tasks = [
        ("Review pricing page copy", "inbox", 1, "Launch", 45, "slack", "slack-1"),
        ("Approve Q1 budget sheet", "inbox", 1, "Sales", 30, "gmail", "gmail-1"),
        ("Fix checkout rounding bug PROJ-482", "planned", 1, "Launch", 60, "jira", "jira-1"),
        ("Write Postgres migration blog post", "planned", 3, "Launch", 45, "trello", "trello-1"),
        ("Call the accountant", "planned", 2, "Personal", 20, "ms_todo", "ms_todo-1"),
        ("Schedule 2 hiring interviews", "inbox", 1, "Personal", 20, "notion", "notion-2"),
    ]
    for i, (title, status, prio, proj, mins, src, sid) in enumerate(demo_tasks):
        d = (today + timedelta(days=i % 2)).isoformat()
        cur = db.execute(
            "INSERT INTO tasks(title,status,priority,project,duration_min,planned_date,source,source_id,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (title, status, prio, proj, mins, d if status == "planned" else None, src, sid, now_iso(), now_iso()))
        db.execute("INSERT OR IGNORE INTO inbox_mirror(connector,source_id,title,task_id) VALUES(?,?,?,?)",
                   (src, sid, title, cur.lastrowid))
    db.execute("INSERT INTO events(title,date,start_min,end_min,calendar,color,conference) VALUES(?,?,?,?,?,?,?)",
               ("Team standup", today.isoformat(), 570, 585, "Work", "#4f46e5", "Zoom"))
    db.execute("INSERT INTO events(title,date,start_min,end_min,calendar,color) VALUES(?,?,?,?,?,?)",
               ("Deep work — launch plan", today.isoformat(), 600, 720, "Work", "#0ea5e9"))
    db.execute("INSERT INTO goals(title,date) VALUES(?,?)", ("Ship the pricing page review", today.isoformat()))
    db.execute("INSERT INTO goals(title,date) VALUES(?,?)", ("Clear the inbox to zero", today.isoformat()))
    db.execute("INSERT INTO goals(title,date) VALUES(?,?)", ("Fix the checkout rounding bug", today.isoformat()))
    db.commit()
    return jsonify({"ok": True, "tasks": len(demo_tasks)})


# ---------------------------------------------------------------- MCP (JSON-RPC 2.0)
@app.route("/mcp", methods=["POST"])
def mcp():
    db = get_db()
    data = request.get_json(force=True) or {}
    method = data.get("method", "")
    params = data.get("params", {}) or {}
    req_id = data.get("id")

    def ok(result):
        return jsonify({"jsonrpc": "2.0", "id": req_id, "result": result})

    def err(code, msg):
        return jsonify({"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": msg}})

    if method == "initialize":
        return ok({"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                   "serverInfo": {"name": "inboxloop-mcp", "version": VERSION}})
    if method == "tools/list":
        return ok({"tools": tool_schema()})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments", {}) or {}
        if name not in TOOL_NAMES:
            return err(-32602, f"unknown tool: {name}")
        try:
            if name == "list_tasks":
                q = "SELECT * FROM tasks WHERE 1=1"; a = []
                if args.get("status"):
                    q += " AND status=?"; a.append(args["status"])
                if args.get("date"):
                    q += " AND planned_date=?"; a.append(args["date"])
                return ok({"tasks": [task_out(t) for t in db.execute(q, a).fetchall()]})
            if name == "create_task":
                tid = insert_task(db, apply_nlp_to_task(args["text"]))
                return ok({"task": task_out(db.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone())})
            if name == "get_task":
                t = db.execute("SELECT * FROM tasks WHERE id=?", (args["task_id"],)).fetchone()
                return ok({"task": task_out(t) if t else None})
            if name == "complete_task":
                db.execute("UPDATE tasks SET status='done', updated_at=? WHERE id=?", (now_iso(), args["task_id"]))
                db.commit()
                return ok({"ok": True})
            if name == "plan_task":
                db.execute("UPDATE tasks SET planned_date=?, planned_time=?, status='planned', updated_at=? WHERE id=?",
                           (args["date"], args.get("time"), now_iso(), args["task_id"]))
                db.commit()
                return ok({"ok": True})
            if name == "snooze_task":
                db.execute("UPDATE tasks SET planned_date=?, status='planned', updated_at=? WHERE id=?",
                           (args["until"], now_iso(), args["task_id"]))
                db.commit()
                return ok({"ok": True})
            if name == "delete_task":
                db.execute("DELETE FROM tasks WHERE id=?", (args["task_id"],))
                db.commit()
                return ok({"ok": True})
            if name == "list_events":
                q = "SELECT * FROM events WHERE 1=1"; a = []
                if args.get("from"):
                    q += " AND date>=?"; a.append(args["from"])
                if args.get("to"):
                    q += " AND date<=?"; a.append(args["to"])
                return ok({"events": rows_dict(db.execute(q + " ORDER BY date, start_min", a).fetchall())})
            if name == "create_event":
                start = parse_time_str(args["start"]); end = parse_time_str(args["end"])
                cur = db.execute("INSERT INTO events(title,date,start_min,end_min,created_at) VALUES(?,?,?,?,?)",
                                 (args["title"], args["date"], start, end, now_iso()))
                db.commit()
                return ok({"event": row_dict(db.execute("SELECT * FROM events WHERE id=?", (cur.lastrowid,)).fetchone())})
            if name == "delete_event":
                db.execute("DELETE FROM events WHERE id=?", (args["event_id"],))
                db.commit()
                return ok({"ok": True})
            if name == "list_time_slots":
                q = "SELECT * FROM time_slots WHERE 1=1"; a = []
                if args.get("date"):
                    q += " AND date=?"; a.append(args["date"])
                return ok({"time_slots": rows_dict(db.execute(q, a).fetchall())})
            if name == "create_time_slot":
                cur = db.execute("INSERT INTO time_slots(title,date,start_min,end_min) VALUES(?,?,?,?)",
                                 (args["title"], args["date"], parse_time_str(args["start"]), parse_time_str(args["end"])))
                db.commit()
                return ok({"time_slot": row_dict(db.execute("SELECT * FROM time_slots WHERE id=?", (cur.lastrowid,)).fetchone())})
            if name == "auto_schedule":
                day = args.get("date", date.today().isoformat())
                ws, we = work_minutes()
                busy = day_blocks(day)
                tasks = [task_out(t) for t in db.execute(
                    "SELECT * FROM tasks WHERE status IN ('inbox','planned') AND planned_time IS NULL").fetchall()]
                tasks = [{**t, "deadline": date.fromisoformat(t["deadline"]) if t.get("deadline") else None} for t in tasks]
                placements = auto_schedule(tasks, busy, ws, we)
                for p in placements:
                    db.execute("UPDATE tasks SET planned_date=?, planned_time=?, status='planned' WHERE id=?",
                               (day, minutes_to_str(p["start_min"]), p["task_id"]))
                db.commit()
                return ok({"date": day, "placed": placements})
            if name == "list_projects":
                return ok({"projects": rows_dict(db.execute("SELECT * FROM projects").fetchall())})
            if name == "list_inbox":
                q = "SELECT * FROM tasks WHERE status='inbox'"; a = []
                if args.get("source"):
                    q += " AND source=?"; a.append(args["source"])
                return ok({"inbox": [task_out(t) for t in db.execute(q, a).fetchall()]})
            if name == "import_from_connector":
                items = sample_items(args["connector"])
                created = 0
                for item in items:
                    if db.execute("SELECT id FROM inbox_mirror WHERE connector=? AND source_id=?",
                                  (args["connector"], item["source_id"])).fetchone():
                        continue
                    tid = insert_task(db, apply_automations(to_task(item)))
                    db.execute("INSERT INTO inbox_mirror(connector,source_id,title,task_id) VALUES(?,?,?,?)",
                               (args["connector"], item["source_id"], item["title"], tid))
                    created += 1
                db.commit()
                return ok({"imported": created})
            if name == "daily_briefing":
                d = date.fromisoformat(args["date"]) if args.get("date") else date.today()
                tasks = [task_out(t) for t in db.execute("SELECT * FROM tasks").fetchall()]
                events = rows_dict(db.execute("SELECT * FROM events WHERE date=?", (d.isoformat(),)).fetchall())
                goals = rows_dict(db.execute("SELECT * FROM goals WHERE date=?", (d.isoformat(),)).fetchall())
                return ok({"briefing": daily_briefing(tasks, events, goals, d)})
            if name == "list_goals":
                return ok({"goals": rows_dict(db.execute("SELECT * FROM goals WHERE date=?", (date.today().isoformat(),)).fetchall())})
            if name == "search":
                like = f"%{args['query']}%"
                return ok({"tasks": [task_out(t) for t in db.execute(
                    "SELECT * FROM tasks WHERE title LIKE ? OR description LIKE ?", (like, like)).fetchall()]})
        except Exception as exc:  # noqa: BLE001
            return err(-32603, str(exc))
        return err(-32601, f"tool not implemented: {name}")
    return err(-32601, f"method not found: {method}")


@app.route("/health")
def health():
    return jsonify({"app": "InboxLoop", "version": VERSION, "status": "ok"})


if __name__ == "__main__":
    with app.app_context():
        seed_defaults()
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=False)
