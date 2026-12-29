# InboxLoop — free Akiflow clone (universal inbox + time-blocking planner)

InboxLoop is a free, clean-room clone of **Akiflow** (akiflow.com), the
keyboard-first time-blocking planner whose killer feature is a **universal
inbox**: tasks from Gmail, Slack, Notion, Asana, Jira, GitHub and a dozen
more tools land in one list, then get dragged onto the calendar as time
blocks. Own code, no Akiflow branding, MIT licence, free forever —
Akiflow Pro costs $34/month ($19/month yearly) with no free plan.

## What it does

- **Universal inbox** — 19 native connectors (Gmail, Outlook Email, Slack,
  Microsoft Teams, Notion, Asana, ClickUp, Trello, Todoist, Microsoft To Do,
  Jira, GitHub, Linear, Google/Outlook/iCloud Calendar, Zoom, Zapier, IFTTT).
  Connect one and its items land in the inbox; completing a task here marks
  it done in the source too (**two-way sync**, mirrored locally). Live OAuth
  needs your own app credentials (BYOK) — demo mode imports realistic items
  with no keys at all. Import options per connector: all / only assigned to
  me / only unread.
- **Capture in plain English** — "Call John tomorrow 3pm for 1 hour #sales
  @phone !high" parses to a dated, timed, 60-minute P1 task in the Launch
  project. Weekdays, month names, "next Monday", "in 3 days", "due Friday",
  recurrence ("every week") all work. Live preview under the box.
- **Time blocking** — drag inbox tasks onto the day grid, drag project chips
  to block project time, drag blocks to move them. Day / week / month views.
  Events carry guests, location, visibility (public/private/busy), colour,
  conference links and recurrence (recurring events expand into the view).
  **Conflict detection** flags overlaps in red.
- **Auto-scheduling** — ⚡ Auto-schedule fills free slots around meetings by
  priority then deadline, splitting long tasks across gaps. The **🪄 Magic
  button** replans undone past blocks into the next free slots.
- **Time slots** — recurring focus blocks (daily / weekdays / weekly) with a
  task countdown (done/total + %).
- **Command bar (Ctrl/⌘K)** — quick-add with `#project` `@tag` `!high`
  `for 1 hour` syntax, plus commands (`plan`, `ritual`, `focus`, `stats`).
- **Keyboard-first** — `N` new task, `/` quick-add, `←`/`→` previous/next
  day, `G` then `D` today, `?` help. Full shortcut list on the Help page.
- **Aki, the AI assistant** — briefs your day, plans it, replans overdue
  work, captures tasks from text. A **local rule-based stand-in**, labelled
  as such; paste your own LLM key in Settings (BYOK) for a live assistant.
  No key is ever required and no network call is made.
- **MCP server** — the same 19-tool surface as Akiflow's hosted MCP server
  (live June 2026), over JSON-RPC 2.0 at `POST /mcp`, so Claude, ChatGPT or
  Cursor can read and act on tasks, calendar and time slots. Tool list at
  `GET /mcp/tools`.
- **Rituals** — Daily Planning (review yesterday, pick top 3, clear the
  inbox) and Daily Shutdown (review today, replan, write tomorrow's top 3).
- **Focus mode** — one task at a time with a 25/50/90-minute timer; sessions
  are logged and counted in Stats.
- **Stats** — completion rate, planned vs done per day, focus hours, time by
  project.
- **Availability & booking** — share free slots on a public page
  (`/book/<slug>`); bookings create real events and double-booking is
  rejected.
- **Meeting Assistant (stand-in)** — paste a transcript → summary + action
  items → turn them into tasks in one click. A live call join is a BYOK slot.
- **AI Workflows** — automation rules ("Gmail items → auto-plan today",
  "set priority P1", "add tag") that run on import.
- **Team** — members, shared team schedule, shared availability. Billing:
  $0, always free.
- **Projects, folders, sections, labels, tags, task history, daily goals,
  dark mode, offline app shell (service worker), PWA manifest, JSON export.**

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py        # http://127.0.0.1:5000
```

First run seeds settings and all 19 connectors; click **Load demo data** on
the Planner page for a realistic sample week. Tests: `python -m pytest -q`
(37 tests).

## AI stand-ins vs live AI

Every feature that needs a closed model or a paid service in the original is
a deterministic local stand-in here, labelled as such in the UI:

| Original | InboxLoop |
|---|---|
| Aki (LLM assistant) | Rule-based local stand-in + BYOK LLM key slot |
| AI auto-scheduling | Deterministic priority/deadline scheduler |
| MCP hosted server | Local 19-tool MCP server (same tool surface) |
| Live OAuth sync (Gmail, Slack…) | Demo-mode import + two-way sync mirror; live OAuth is BYOK |
| Meeting Assistant live bot | Transcript → summary + action items (paste a transcript) |
| Native Mac/Windows/iOS/Android/watch apps | Responsive web app + PWA manifest (installable) |

## Comparison

See [COMPARISON.md](COMPARISON.md) — 59 of Akiflow's 70 features done,
11 partial. The remaining gaps are physical or BYOK-only: native apps,
live OAuth, live Zoom join, push/email reminders, OS-global quick-add.

## Licence

MIT — see [LICENSE](LICENSE).
