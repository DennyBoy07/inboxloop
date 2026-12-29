"""Scheduling engine for InboxLoop (free Akiflow clone).

- Free-slot finding inside working hours, around fixed events.
- Auto-scheduling: place unscheduled tasks into open gaps by priority then
  deadline (Akiflow "Time-block your day automatically" / Smart Time Slots).
- Conflict detection for overlapping events/blocks.
- Magic replan: move undone blocks that are in the past to the next free slot.
- Time-slot countdown: tasks inside a slot + completion progress.
All deterministic, local, no model.
"""
from datetime import date, datetime, time, timedelta

DEFAULT_WORK_START = time(9, 0)
DEFAULT_WORK_END = time(18, 0)


def to_minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def from_minutes(m: int) -> time:
    return time(m // 60 % 24, m % 60)


def overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return a_start < b_end and b_start < a_end


def find_free_slots(busy: list[tuple[int, int]], work_start: int, work_end: int,
                    min_len: int = 15) -> list[tuple[int, int]]:
    """busy = [(start_min, end_min)] sorted. Returns free gaps >= min_len."""
    free = []
    cursor = work_start
    for s, e in sorted(busy):
        if s > cursor:
            free.append((cursor, s))
        cursor = max(cursor, e)
    if cursor < work_end:
        free.append((cursor, work_end))
    return [(s, e) for s, e in free if e - s >= min_len]


def detect_conflicts(blocks: list[dict]) -> list[tuple[dict, dict]]:
    """blocks: dicts with start_min/end_min. Returns overlapping pairs."""
    out = []
    ordered = sorted(blocks, key=lambda b: b["start_min"])
    for i in range(len(ordered)):
        for j in range(i + 1, len(ordered)):
            a, b = ordered[i], ordered[j]
            if overlaps(a["start_min"], a["end_min"], b["start_min"], b["end_min"]):
                out.append((a, b))
            elif b["start_min"] >= a["end_min"]:
                break
    return out


def auto_schedule(tasks: list[dict], busy: list[tuple[int, int]],
                  work_start: int = 540, work_end: int = 1080,
                  day: date | None = None) -> list[dict]:
    """Place unscheduled tasks into free slots.

    tasks: dicts with id, duration_min, priority (1 high..3 low, None=2),
    deadline (date or None), title. Returns placements:
    [{task_id, start_min, end_min, split: bool}]. Tasks that do not fit are
    left out (caller reports them as unscheduled). Long tasks split across
    gaps when a single gap is too small.
    """
    ordered = sorted(
        tasks,
        key=lambda t: (t.get("priority") or 2,
                       t.get("deadline") or date.max,
                       t.get("title", "")),
    )
    free = find_free_slots(busy, work_start, work_end, min_len=15)
    placements = []
    for task in ordered:
        remaining = task["duration_min"]
        first = True
        for idx, (fs, fe) in enumerate(list(free)):
            if remaining <= 0:
                break
            gap = fe - fs
            if gap < 15:
                continue
            take = min(gap, remaining)
            placements.append({
                "task_id": task["id"],
                "start_min": fs,
                "end_min": fs + take,
                "split": not first,
            })
            first = False
            remaining -= take
            if take == gap:
                free[idx] = (fs, fs)  # consumed
            else:
                free[idx] = (fs + take, fe)
        free = [(s, e) for s, e in free if e - s >= 15]
    return placements


def magic_replan(undone_blocks: list[dict], busy: list[tuple[int, int]],
                 work_start: int = 540, work_end: int = 1080) -> list[dict]:
    """Akiflow 'magic button': move undone past blocks to the next free slot."""
    tasks = [{
        "id": b["task_id"],
        "duration_min": b["end_min"] - b["start_min"],
        "priority": b.get("priority"),
        "deadline": b.get("deadline"),
        "title": b.get("title", ""),
    } for b in undone_blocks]
    return auto_schedule(tasks, busy, work_start, work_end)


def slot_progress(tasks_in_slot: list[dict]) -> dict:
    """Task countdown: how many tasks in a slot, how many done."""
    total = len(tasks_in_slot)
    done = sum(1 for t in tasks_in_slot if t.get("status") == "done")
    return {"total": total, "done": done,
            "pct": round(100 * done / total) if total else 0}
