"""Aki — the AI executive assistant stand-in for InboxLoop.

Akiflow's Aki is a conversational assistant for planning, capture and
rescheduling, reachable in-app, by email and on WhatsApp, with daily
briefings and reminders. A real Aki needs a closed LLM; here it is a
deterministic rule-based stand-in (labelled as such in the UI) plus a BYOK
slot in Settings: paste your own LLM key and the stand-in becomes the
upgrade path. No key is ever required and no network call is made.
"""
from datetime import date, timedelta

from .nlp import parse_natural


def daily_briefing(tasks: list[dict], events: list[dict], goals: list[dict],
                   today: date | None = None) -> str:
    today = today or date.today()
    todays = [t for t in tasks if t.get("planned_date") == today.isoformat()]
    overdue = [t for t in tasks
               if t.get("planned_date") and t["planned_date"] < today.isoformat()
               and t.get("status") != "done"]
    done_today = [t for t in todays if t.get("status") == "done"]
    pending = [t for t in todays if t.get("status") != "done"]
    lines = [f"Good morning — here is your day, {today.strftime('%A %d %B')}."]
    lines.append(f"You have {len(pending)} task(s) planned and "
                 f"{len(events)} event(s) on the calendar.")
    if overdue:
        lines.append(f"{len(overdue)} task(s) are overdue — say 'replan overdue' "
                     "and I will move them to the next free slot.")
    if goals:
        top = [g["title"] for g in goals[:3]]
        lines.append("Today's top goals: " + "; ".join(top) + ".")
    if pending:
        first = sorted(pending, key=lambda t: (t.get("priority") or 2))[0]
        lines.append(f"Start with: {first['title']} "
                     f"({first.get('duration_min', 30)} min).")
    if done_today:
        lines.append(f"Already done today: {len(done_today)} task(s). Nice work.")
    return "\n".join(lines)


def plan_day(tasks: list[dict], events: list[dict], today: date | None = None) -> dict:
    """Return a suggested order for today's unscheduled tasks."""
    today = today or date.today()
    unscheduled = [t for t in tasks
                   if t.get("status") in ("inbox", "planned")
                   and not t.get("planned_time")
                   and (not t.get("planned_date") or t["planned_date"] <= today.isoformat())]
    ordered = sorted(unscheduled,
                     key=lambda t: (t.get("priority") or 2,
                                    t.get("deadline") or "9999-12-31"))
    return {"date": today.isoformat(), "suggested_order": [t["id"] for t in ordered],
            "count": len(ordered)}


def answer(message: str, ctx: dict) -> str:
    """Rule-based reply to a chat message. ctx carries tasks/events/goals."""
    msg = message.strip().lower()
    today = ctx.get("today") or date.today()
    tasks = ctx.get("tasks", [])
    events = ctx.get("events", [])
    goals = ctx.get("goals", [])

    if any(w in msg for w in ("brief", "morning", "my day", "today")):
        return daily_briefing(tasks, events, goals, today)
    if "replan overdue" in msg or ("replan" in msg and "overdue" in msg):
        overdue = [t for t in tasks
                   if t.get("planned_date") and t["planned_date"] < today.isoformat()
                   and t.get("status") != "done"]
        return (f"I found {len(overdue)} overdue task(s). Use the Magic button "
                "on the calendar (or 'Auto-schedule') and I will move them to "
                "the next free slots." if overdue else "Nothing is overdue. You are clear.")
    if "plan my day" in msg or "plan today" in msg or "schedule my day" in msg:
        plan = plan_day(tasks, events, today)
        return (f"I would start with {plan['count']} task(s) in this order — "
                "open the calendar and hit Auto-schedule to block them." if plan["count"]
                else "Nothing unscheduled for today. Your day is already blocked.")
    if msg.startswith(("add ", "capture ", "create ")):
        parsed = parse_natural(message)
        return (f"Captured: '{parsed['title']}'"
                + (f" on {parsed['date']}" if parsed["date"] else "")
                + (f" at {parsed['time'][0]}:{parsed['time'][1]:02d}" if parsed["time"] else "")
                + f" ({parsed['duration_min']} min). It is in your inbox.")
    if "focus" in msg:
        pending = [t for t in tasks if t.get("status") != "done"]
        if pending:
            top = sorted(pending, key=lambda t: (t.get("priority") or 2))[0]
            return f"Focus on this one thing: {top['title']}. Open Focus Mode and I will time it."
        return "Everything is done. Take a break."
    if "help" in msg or "what can you do" in msg:
        return ("I can: brief your day ('brief my day'), plan it ('plan my day'), "
                "replan overdue work ('replan overdue'), capture a task "
                "('add Call John tomorrow 3pm for 1 hour'), and pick a focus task "
                "('what should I focus on?'). I am a local rule-based stand-in — "
                "add your own LLM key in Settings for a live assistant.")
    return ("I understood that as a note. Try 'brief my day', 'plan my day', "
            "'replan overdue', or 'add <task> tomorrow 3pm for 1 hour'.")
