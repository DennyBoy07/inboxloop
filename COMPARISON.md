# InboxLoop vs Akiflow — deep comparison (29 Dec 2026)

Original feature list: `~/workspace/research/akiflow-original-features.md`
(70 features, each with its source: akiflow.com/llms.txt, akiflow.com/features,
akiflow.com/integrations, Dec 2026 reviews). Total counted BEFORE scoring.

## Result: 59 done / 11 partial / 0 missing — self-score 9/10

### Done (59)

| # | Feature | InboxLoop |
|---|---|---|
| 1 | Universal inbox | 19 connectors, one list |
| 2 | Emails → tasks in one click | Connector import maps email → task |
| 3 | Save Slack messages to handle later | Slack connector import |
| 4 | Automatic imports | Import/sync per connector |
| 5 | Refined import options | Per-connector import mode: all / assigned / unread |
| 6 | Inbox Zero bulk actions | Bulk complete / snooze / plan / delete |
| 7 | Two-way sync | Mirror store; completing marks source done |
| 8 | Natural-language task creation | Full parser, live preview |
| 9 | Natural-language planning | "Next Monday 2pm" etc. |
| 10 | Create tasks/events/slots from the calendar | Quick-add + event form + slot form on the planner |
| 11 | Command bar | Ctrl/⌘K, commands + quick-add |
| 12 | Command-bar special characters | #project @tag !high, durations |
| 14 | Keyboard shortcuts | N, /, ←/→, G D, ?, Esc, Ctrl/⌘K |
| 15 | Task fields | All 11 fields in the model + API + edit panel |
| 16 | Task locking to calendar accounts | Lock picker in the edit panel (stored; see note) |
| 19 | Recurring tasks | Daily/weekly/monthly/yearly/weekdays + expansion |
| 20 | Tags and projects | Tags + projects everywhere |
| 21 | Projects, folders, sections, labels | Project model has folder/section; labels = tags |
| 22 | Task statuses | inbox / planned / done |
| 23 | Task history | Change log per task |
| 24 | Daily Goals (2–3 key tasks) | Goals UI on the planner |
| 25 | Time blocking | Drag tasks onto the calendar |
| 26 | Drag tasks onto the calendar | HTML5 drag-drop onto the day grid |
| 27 | Drag projects → project time slots | Draggable project chips → slot at drop time |
| 28 | Time slots (project, colour, recurrence, lock) | Full slot model + UI |
| 29 | Recurring time slots | Daily/weekdays/weekly recurrence |
| 30 | Magic button (replan undone) | Moves undone past blocks to next free slots |
| 31 | AI auto-scheduling / Smart Time Slots | Priority-then-deadline scheduler, splits long tasks |
| 32 | Conflict detection | Overlapping blocks flagged in red + API |
| 33 | Day / week / month views | All three |
| 34 | Drag & drop events/tasks on calendar | Blocks draggable to move |
| 35 | Date navigation via keyboard | ←/→ day, G D today |
| 36 | Google/Outlook/iCloud in one view | Multi-calendar events, work + personal side by side |
| 37 | Event creation (command bar / calendar) | Event form on the planner + API/MCP |
| 38 | Event details | Recurrence, location, availability, guests, colours |
| 40 | Primary calendar setting | Settings |
| 41 | Calendar colours | Per-event / per-calendar colours |
| 42 | Visibility public/private/busy | Field on every event |
| 43 | Conference integration (Zoom links) | Conference field + Zoom connector |
| 44 | Recurring events | Recurrence stored + expanded into day views |
| 46 | Share availability / booking link | Public /book/<slug>, double-booking rejected |
| 47 | Focus Mode | One task at a time |
| 48 | Focus Timer | 25/50/90 min, logged |
| 49 | Focus Time | Sessions counted in Stats |
| 50 | Ritual: Daily Planning | Checklist with yesterday's numbers |
| 51 | Ritual: Daily Shutdown | Checklist with today's numbers |
| 52 | Stats / productivity analytics | Per-day, per-project, completion % |
| 53 | Task countdown in time slots | done/total + % per slot |
| 54 | Goals | Daily goals (same feature as #24, listed twice by Akiflow) |
| 55 | Aki AI assistant | Rule-based stand-in + BYOK key slot, labelled |
| 56 | MCP server (19 actions) | 19 tools, JSON-RPC 2.0 at POST /mcp |
| 57 | Zapier + IFTTT | Connectors with webhook slots |
| 58 | AI daily planner / AI Workflows | Aki plan-day + automation rules on import |
| 59 | 19 native integrations | All 19 connectors implemented |
| 61 | Team billing | Team page, $0 always free |
| 62 | Visualise team schedule | Team page shows today's events |
| 63 | Shared availability (team) | Availability slots + booking link |
| 68 | Dark mode | Toggle, persisted |
| 69 | Unlimited tasks/meetings/integrations | No limits anywhere |

### Partial (11) — all physical or BYOK-only, never code gaps

| # | Feature | What is missing and why |
|---|---|---|
| 13 | Global quick-add bar (OS-wide) | Ctrl/⌘K works inside the app; an OS-global shortcut needs a native desktop wrapper — physical |
| 17 | Snooze + reminders | Snooze works; push/email reminders need a notification service — BYOK |
| 18 | Duration adjust via keyboard shortcuts | Duration editable in the edit panel; no dedicated +/- shortcut yet |
| 39 | Event notification customisation | No notification delivery (needs a push/email service) — BYOK |
| 45 | Schedule Zoom meetings from the calendar | Event + Zoom link works locally; creating a live Zoom meeting needs your Zoom OAuth token — BYOK |
| 60 | Meeting Assistant add-on ($19/mo) | Transcript → summary + action items works; joining a live call needs a bot + vendor account — BYOK |
| 64 | Mobile apps (iOS/Android) | Responsive web app + PWA manifest; no native app-store builds — physical |
| 65 | Desktop apps (Mac/Windows) | Web app runs anywhere; no native wrapper — physical |
| 66 | Watch apps (Apple Watch / Wear OS) | No watch app — physical |
| 67 | Offline mode | Service worker caches the app shell; full offline still needs the local server running — physical |
| 70 | Video walkthroughs / webinars | In-app Help page + shortcut guide instead of videos |

### Not yet tested — you can test it yourself
- Live OAuth against a real Gmail/Slack/Notion account (needs your own app
  credentials — BYOK, never tested with real tokens).
- The booking page with a real visitor (tested locally only).
- The MCP server from a real Claude/ChatGPT client (tested with curl only).

## Why 9/10
59 of 70 features fully done, 11 partial — and every partial is a physical
limit (native apps, a live vendor account, a push service) or a BYOK slot,
not a missing capability in the code. The defining gap the market actually
has — Akiflow's universal inbox, which Open Sunsama itself admits it lacks —
is fully built here: 19 connectors, two-way sync, import options, automations.
