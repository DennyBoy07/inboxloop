"""Tests for the natural-language parser."""
from datetime import date

from inboxloop.nlp import expand_recurrence, parse_natural

BASE = date(2026, 12, 29)  # a Tuesday


def test_basic_title_only():
    p = parse_natural("Buy milk", BASE)
    assert p["title"] == "Buy milk"
    assert p["duration_min"] == 30
    assert p["date"] is None


def test_today_time_duration_project_tag_priority():
    p = parse_natural("Call John today at 3pm for 1 hour #sales @phone !high", BASE)
    assert p["title"] == "Call John"
    assert p["date"] == BASE
    assert p["time"] == (15, 0)
    assert p["duration_min"] == 60
    assert p["project"] == "sales"
    assert p["tags"] == ["phone"]
    assert p["priority"] == 1


def test_next_monday():
    p = parse_natural("Review PR next Monday 2pm", BASE)
    assert p["date"] == date(2027, 1, 4)  # next Monday after Tue 29 Dec 2026
    assert p["time"] == (14, 0)


def test_tomorrow_minutes():
    p = parse_natural("Buy printer ink tomorrow 30min", BASE)
    assert p["date"] == date(2026, 12, 30)
    assert p["duration_min"] == 30


def test_recurrence_weekly():
    p = parse_natural("Team sync every week", BASE)
    assert p["recurrence"] == "weekly"


def test_month_name_date():
    p = parse_natural("Renew domain 5 Jan", BASE)
    assert p["date"] == date(2027, 1, 5)


def test_24h_time():
    p = parse_natural("Deploy at 15:30", BASE)
    assert p["time"] == (15, 30)


def test_deadline():
    p = parse_natural("Board deck due Friday", BASE)
    assert p["deadline"] == date(2027, 1, 1)  # Friday after Tue 29 Dec


def test_expand_recurrence_daily():
    days = expand_recurrence(date(2026, 12, 29), "daily", 3)
    assert days == [date(2026, 12, 29), date(2026, 12, 30), date(2026, 12, 31)]


def test_expand_recurrence_weekdays_skips_weekend():
    days = expand_recurrence(date(2026, 12, 31), "weekdays", 3)  # Thu 31 Dec
    assert days[1] == date(2027, 1, 1)  # Fri
    assert days[2] == date(2027, 1, 4)  # Mon, skips Sat/Sun
