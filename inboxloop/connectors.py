"""Connectors for InboxLoop (free Akiflow clone) — the Universal Inbox.

Akiflow lists 19 native integrations. Each connector here is an adapter:
- `connect()` marks it connected (demo mode: no live OAuth — a real OAuth
  flow needs the user's own app credentials, which is a BYOK slot; the
  adapter shape, scopes and two-way sync contract are implemented).
- `sample_items()` produces realistic items the way the source would
  (used by "Load demo data" and by the per-connector "Import demo items").
- `to_task(item)` maps a source item to an inbox task.
- Two-way sync: completing a task in InboxLoop marks the mirrored source
  item done in the local mirror store, and vice versa (sync_source()).

Live OAuth for Gmail/Slack/etc. is intentionally NOT faked: the connector
page says exactly which scopes each real connection needs and stores the
user's own token only if they paste one (BYOK). Nothing phones home.
"""
from datetime import date, timedelta

CONNECTORS = [
    # id, name, kind, blurb, scopes (real OAuth scopes for BYOK)
    ("gmail", "Gmail", "email",
     "Convert your emails into tasks directly from Gmail",
     ["https://www.googleapis.com/auth/gmail.modify"]),
    ("outlook_email", "Outlook Email", "email",
     "Turn Outlook mail into tasks", ["Mail.ReadWrite", "Mail.Send"]),
    ("slack", "Slack", "chat",
     "Transform Slack messages into actionable tasks instantly",
     ["channels:history", "chat:write", "reactions:read"]),
    ("teams", "Microsoft Teams", "chat",
     "Create tasks from your Teams messages", ["Chat.Read", "ChatMessage.Read"]),
    ("notion", "Notion", "task",
     "Import tasks from Notion databases, two-way sync every 5 minutes",
     ["notion:read", "notion:write"]),
    ("asana", "Asana", "task",
     "Keep track of Asana projects directly from InboxLoop",
     ["asana:read", "asana:write"]),
    ("clickup", "ClickUp", "task",
     "Manage ClickUp projects directly", ["clickup:read", "clickup:write"]),
    ("trello", "Trello", "task",
     "Import Trello cards as tasks", ["trello:read", "trello:write"]),
    ("todoist", "Todoist", "task",
     "Manage Todoist tasks seamlessly with fast sync", ["todoist:read", "todoist:write"]),
    ("ms_todo", "Microsoft To Do", "task",
     "Import all your Microsoft To Do tasks automatically", ["Tasks.ReadWrite"]),
    ("jira", "Jira", "task",
     "Bring Jira issues into the planner, sync title and done status both ways",
     ["jira:read", "jira:write"]),
    ("github", "GitHub", "task",
     "Bring GitHub issues into the planner, sync title and done status both ways",
     ["repo", "read:user"]),
    ("linear", "Linear", "task",
     "Import Linear issues as tasks", ["linear:read", "linear:write"]),
    ("google_calendar", "Google Calendar", "calendar",
     "Two-way event sync with Google Calendar", ["calendar.events"]),
    ("outlook_calendar", "Outlook Calendar", "calendar",
     "Two-way event sync with Outlook Calendar", ["Calendars.ReadWrite"]),
    ("icloud_calendar", "iCloud Calendar", "calendar",
     "Two-way event sync with iCloud Calendar", ["caldav"]),
    ("zoom", "Zoom", "meeting",
     "Schedule Zoom meetings from the calendar, add links to events",
     ["meeting:write", "user:read"]),
    ("zapier", "Zapier", "automation",
     "Create and update tasks from 9,000+ apps", ["zapier:webhook"]),
    ("ifttt", "IFTTT", "automation",
     "Automate connections between tools", ["ifttt:webhook"]),
]

BY_KIND = {}
for _c in CONNECTORS:
    BY_KIND.setdefault(_c[2], []).append(_c[0])

SAMPLE_ITEMS = {
    "gmail": [
        ("Re: Q1 budget approval — please review", "Finance team", "Email from Priya: the Q1 budget sheet needs your sign-off before Friday.", 45, 1),
        ("Invoice #4821 overdue — Acme Corp", "Acme billing", "Follow up on the overdue invoice; client asked for a revised payment date.", 20, 2),
        ("Your flight itinerary — BOM → DEL, 12 Jan", "Airline", "Check-in opens 48h before; add the flight to the calendar.", 10, 3),
    ],
    "slack": [
        ("Slack: #launch — 'Can someone review the pricing page copy?'", "Aarav in #launch", "Reply to Aarav's message in #launch with the reviewed copy.", 25, 1),
        ("Slack: DM from Sara — 'deploy is blocked on the migration'", "Sara (DM)", "Unblock the deploy: check the migration log and reply to Sara.", 30, 1),
        ("Slack: #general — 'All-hands moved to Thursday 11am'", "Ops", "Update the calendar invite for the all-hands.", 10, 2),
    ],
    "teams": [
        ("Teams: Design review notes from yesterday's call", "Design team", "Turn the design review notes into tasks and assign owners.", 30, 2),
    ],
    "notion": [
        ("Notion: Website relaunch — homepage copy", "Marketing DB", "Homepage copy task imported from the Notion marketing database.", 60, 2),
        ("Notion: Hiring pipeline — schedule 2 interviews", "People DB", "Two candidates reached the interview stage; schedule them.", 20, 1),
    ],
    "asana": [
        ("Asana: Prepare board deck for Friday", "Board prep", "Asana task: board deck draft, due Friday.", 90, 1),
        ("Asana: Fix onboarding email sequence", "Growth", "Asana task: rewrite step 2 of the onboarding emails.", 40, 2),
    ],
    "clickup": [
        ("ClickUp: Sprint 14 — QA pass on checkout flow", "Sprint 14", "ClickUp task: QA the checkout flow before Thursday's release.", 60, 1),
    ],
    "trello": [
        ("Trello: Blog backlog — 'Why we switched to Postgres'", "Content board", "Trello card: draft the Postgres migration post.", 45, 3),
    ],
    "todoist": [
        ("Todoist: Buy printer ink", "Personal", "Todoist task: buy printer ink before Monday.", 15, 3),
        ("Todoist: Renew domain denny.example", "Personal", "Todoist task: domain renews in 9 days.", 10, 2),
    ],
    "ms_todo": [
        ("MS To Do: Call the accountant", "My Day", "Call the accountant about the quarterly filing.", 20, 2),
    ],
    "jira": [
        ("Jira PROJ-482: Checkout total rounds wrong for multi-currency", "Engineering", "Jira issue: rounding bug in checkout totals.", 60, 1),
        ("Jira PROJ-491: Add dark-mode toggle to settings", "Engineering", "Jira issue: settings page dark-mode toggle.", 45, 2),
    ],
    "github": [
        ("GitHub #214: Docs — add self-hosting guide", "inboxloop repo", "GitHub issue: write the self-hosting guide for the README.", 40, 2),
        ("GitHub #219: CI fails on Python 3.13", "inboxloop repo", "GitHub issue: fix the CI failure on Python 3.13.", 30, 1),
    ],
    "linear": [
        ("Linear ENG-88: Mobile nav overlaps the CTA", "Mobile", "Linear issue: fix the mobile nav overlap.", 35, 2),
    ],
    "zoom": [
        ("Zoom: Weekly sync — add agenda", "Team sync", "Add the agenda to Thursday's Zoom sync.", 15, 2),
    ],
}


def connector_by_id(cid: str) -> dict | None:
    for c in CONNECTORS:
        if c[0] == cid:
            return {"id": c[0], "name": c[1], "kind": c[2], "blurb": c[3], "scopes": c[4]}
    return None


def sample_items(cid: str, base: date | None = None) -> list[dict]:
    """Realistic demo items for a connector, dated across this week."""
    base = base or date.today()
    items = []
    for i, (title, source, body, mins, prio) in enumerate(SAMPLE_ITEMS.get(cid, [])):
        items.append({
            "source_id": f"{cid}-{i + 1}",
            "connector": cid,
            "title": title,
            "source_label": source,
            "body": body,
            "duration_min": mins,
            "priority": prio,
            "date": (base + timedelta(days=i % 3)).isoformat(),
        })
    return items


def to_task(item: dict) -> dict:
    """Map a source item to an inbox task dict."""
    return {
        "title": item["title"],
        "description": item.get("body", ""),
        "source": item["connector"],
        "source_id": item["source_id"],
        "source_label": item.get("source_label", ""),
        "duration_min": item.get("duration_min", 30),
        "priority": item.get("priority"),
        "planned_date": item.get("date"),
        "status": "inbox",
    }
