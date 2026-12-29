"""Tests for the scheduling engine."""
from datetime import date

from inboxloop.scheduler import (auto_schedule, detect_conflicts,
                                 find_free_slots, magic_replan, slot_progress)


def test_free_slots_around_meeting():
    busy = [(570, 585)]  # 09:30–09:45 meeting
    free = find_free_slots(busy, 540, 1080)
    assert free[0] == (540, 570)
    assert free[1] == (585, 1080)


def test_conflict_detection():
    blocks = [{"id": 1, "start_min": 600, "end_min": 660},
              {"id": 2, "start_min": 630, "end_min": 690},
              {"id": 3, "start_min": 700, "end_min": 730}]
    pairs = detect_conflicts(blocks)
    assert len(pairs) == 1
    assert pairs[0][0]["id"] == 1 and pairs[0][1]["id"] == 2


def test_no_conflict_adjacent():
    blocks = [{"id": 1, "start_min": 600, "end_min": 660},
              {"id": 2, "start_min": 660, "end_min": 720}]
    assert detect_conflicts(blocks) == []


def test_auto_schedule_priority_order():
    tasks = [
        {"id": 1, "duration_min": 60, "priority": 3, "deadline": None, "title": "low"},
        {"id": 2, "duration_min": 30, "priority": 1, "deadline": None, "title": "high"},
    ]
    placed = auto_schedule(tasks, [], 540, 1080)
    assert placed[0]["task_id"] == 2  # high priority first
    assert placed[0]["start_min"] == 540


def test_auto_schedule_splits_long_task():
    tasks = [{"id": 1, "duration_min": 120, "priority": 1, "deadline": None, "title": "big"}]
    busy = [(600, 1020)]  # only 09:00–10:00 and 17:00–18:00 free
    placed = auto_schedule(tasks, busy, 540, 1080)
    assert len(placed) == 2  # split across the two gaps
    assert placed[0]["end_min"] - placed[0]["start_min"] == 60
    assert placed[1]["split"] is True


def test_auto_schedule_skips_when_no_room():
    tasks = [{"id": 1, "duration_min": 600, "priority": 1, "deadline": None, "title": "huge"}]
    placed = auto_schedule(tasks, [(540, 1080)], 540, 1080)
    assert placed == []


def test_magic_replan_moves_undone():
    undone = [{"task_id": 9, "title": "old", "start_min": 600, "end_min": 660, "priority": 1, "deadline": None}]
    moved = magic_replan(undone, [], 540, 1080)
    assert len(moved) == 1
    assert moved[0]["task_id"] == 9


def test_slot_progress():
    tasks = [{"status": "done"}, {"status": "planned"}, {"status": "done"}]
    p = slot_progress(tasks)
    assert p == {"total": 3, "done": 2, "pct": 67}
