"""MCP server for InboxLoop (free Akiflow clone).

Akiflow exposes a hosted MCP server (live since June 2026) with 19 actions
across tasks, calendar and time slots, so Claude, ChatGPT or Cursor can
read and act on the planner. This is the same surface, served as JSON-RPC
2.0 over HTTP at POST /mcp (plus a human-readable list at GET /mcp/tools).

Tools are read-only unless marked destructive. No auth in the local demo;
deployments should put the endpoint behind an API key (Settings → API key).
"""
from datetime import date

TOOLS = [
    {"name": "list_tasks", "description": "List tasks, optionally filtered by status or date.", "destructive": False,
     "input": {"status": "optional: inbox|planned|done", "date": "optional: YYYY-MM-DD"}},
    {"name": "create_task", "description": "Create a task from natural-language text.", "destructive": True,
     "input": {"text": "required: e.g. 'Call John tomorrow 3pm for 1 hour #sales'"}},
    {"name": "get_task", "description": "Get one task with its history.", "destructive": False,
     "input": {"task_id": "required"}},
    {"name": "complete_task", "description": "Mark a task done (syncs back to its source).", "destructive": True,
     "input": {"task_id": "required"}},
    {"name": "plan_task", "description": "Schedule a task on a date/time.", "destructive": True,
     "input": {"task_id": "required", "date": "required: YYYY-MM-DD", "time": "optional: HH:MM"}},
    {"name": "snooze_task", "description": "Snooze a task to a later date.", "destructive": True,
     "input": {"task_id": "required", "until": "required: YYYY-MM-DD"}},
    {"name": "delete_task", "description": "Delete a task.", "destructive": True,
     "input": {"task_id": "required"}},
    {"name": "list_events", "description": "List calendar events for a date range.", "destructive": False,
     "input": {"from": "optional: YYYY-MM-DD", "to": "optional: YYYY-MM-DD"}},
    {"name": "create_event", "description": "Create a calendar event.", "destructive": True,
     "input": {"title": "required", "date": "required", "start": "required: HH:MM", "end": "required: HH:MM"}},
    {"name": "delete_event", "description": "Delete a calendar event.", "destructive": True,
     "input": {"event_id": "required"}},
    {"name": "list_time_slots", "description": "List time slots (blocked focus periods).", "destructive": False,
     "input": {"date": "optional: YYYY-MM-DD"}},
    {"name": "create_time_slot", "description": "Create a recurring or one-off time slot.", "destructive": True,
     "input": {"title": "required", "date": "required", "start": "required", "end": "required"}},
    {"name": "auto_schedule", "description": "Auto-schedule unscheduled tasks into free slots for a day.", "destructive": True,
     "input": {"date": "optional: YYYY-MM-DD"}},
    {"name": "list_projects", "description": "List projects with task counts.", "destructive": False, "input": {}},
    {"name": "list_inbox", "description": "List unprocessed universal-inbox items by source.", "destructive": False,
     "input": {"source": "optional: connector id"}},
    {"name": "import_from_connector", "description": "Import demo items from a connector into the inbox.", "destructive": True,
     "input": {"connector": "required: connector id"}},
    {"name": "daily_briefing", "description": "Get Aki's daily briefing for a date.", "destructive": False,
     "input": {"date": "optional: YYYY-MM-DD"}},
    {"name": "list_goals", "description": "List daily goals.", "destructive": False, "input": {}},
    {"name": "search", "description": "Search tasks, events and projects by text.", "destructive": False,
     "input": {"query": "required"}},
]

TOOL_NAMES = [t["name"] for t in TOOLS]


def tool_schema() -> list[dict]:
    return [{"name": t["name"], "description": t["description"],
             "inputSchema": {"type": "object", "properties": t["input"]},
             "destructive": t["destructive"]} for t in TOOLS]
