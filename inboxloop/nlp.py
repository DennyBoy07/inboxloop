"""Natural-language parsing for InboxLoop (free Akiflow clone).

Parses plain-English task input the way Akiflow does, e.g.
  "Call John today at 3pm for 1 hour #sales @phone !high"
  "Review PR next Monday 2pm every week"
  "Buy milk tomorrow 30min"

Extracts: title, date, time, duration, priority, project (#...), tags (@...),
recurrence (every day/week/month/year, weekdays) and deadline.
Deterministic, no network, no model — a rule-based stand-in for Akiflow's
NLP, labelled as such in the UI.
"""
import re
from datetime import date, datetime, time, timedelta

WEEKDAYS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2, "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}
MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
PRIORITY_WORDS = {"p1": 1, "high": 1, "!high": 1, "urgent": 1,
                  "p2": 2, "medium": 2, "med": 2,
                  "p3": 3, "low": 3, "!low": 3}


def _next_weekday(base: date, target: int, strict_next: bool = False) -> date:
    """Next date with weekday == target. strict_next forces next week even if today."""
    delta = (target - base.weekday()) % 7
    if delta == 0 and (strict_next or True):
        # "Monday" on a Monday means next Monday, unless it is "this Monday"
        delta = 7 if strict_next else delta
    if delta == 0:
        delta = 7
    return base + timedelta(days=delta)


def parse_natural(text: str, base: date | None = None) -> dict:
    """Parse natural-language task text. Returns a dict of extracted fields."""
    base = base or date.today()
    result = {
        "title": text.strip(),
        "date": None,          # date object or None
        "time": None,          # (hour, minute) or None
        "duration_min": 30,    # default 30 min
        "priority": None,      # 1 high, 2 medium, 3 low
        "project": None,
        "tags": [],
        "recurrence": None,    # 'daily' | 'weekly' | 'monthly' | 'yearly' | 'weekdays'
        "deadline": None,
    }
    s = " " + text.strip() + " "
    low = s.lower()

    # --- project #name and tags @name ---
    m = re.search(r"#([A-Za-z0-9][\w-]*)", s)
    if m:
        result["project"] = m.group(1)
        s = s.replace(m.group(0), " ")
        low = s.lower()
    for tag in re.findall(r"@([A-Za-z0-9][\w-]*)", s):
        result["tags"].append(tag)
        s = re.sub(r"@" + re.escape(tag) + r"\b", " ", s)
        low = s.lower()

    # --- priority ---
    for word, prio in PRIORITY_WORDS.items():
        if re.search(r"(^|\s)" + re.escape(word) + r"(\s|$)", low):
            result["priority"] = prio
            s = re.sub(r"(?i)(^|\s)" + re.escape(word) + r"(\s|$)", " ", s)
            low = s.lower()
            break
    m = re.search(r"!([123])\b", s)
    if m and result["priority"] is None:
        result["priority"] = int(m.group(1))
        s = s.replace(m.group(0), " ")
        low = s.lower()

    # --- recurrence ---
    rec_patterns = [
        (r"\bevery\s+day\b", "daily"),
        (r"\bdaily\b", "daily"),
        (r"\bevery\s+week\b", "weekly"),
        (r"\bweekly\b", "weekly"),
        (r"\bevery\s+month\b", "monthly"),
        (r"\bmonthly\b", "monthly"),
        (r"\bevery\s+year\b", "yearly"),
        (r"\byearly\b", "yearly"),
        (r"\bweekdays\b", "weekdays"),
        (r"\bevery\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", "weekly"),
    ]
    for pat, rec in rec_patterns:
        if re.search(pat, low):
            result["recurrence"] = rec
            s = re.sub(pat, " ", s, flags=re.I)
            low = s.lower()
            break

    # --- deadline: "due Friday", "deadline 5 Jan" (extract BEFORE the
    # general date parse, so "Friday" is the deadline, not the plan date) ---
    m = re.search(r"\b(?:due|deadline)\s+(.+)$", s, flags=re.I)
    if m:
        sub = parse_natural(m.group(1), base)
        if sub["date"]:
            result["deadline"] = sub["date"]
            s = s[: m.start()] + " "
            low = s.lower()

    # --- duration: "for 1 hour", "for 90 min", "2h", "45m" ---
    m = re.search(r"\bfor\s+(\d+(?:\.\d+)?)\s*(hours?|hrs?|h)\b", low)
    if not m:
        m = re.search(r"\bfor\s+(\d+)\s*(minutes?|mins?|m)\b", low)
    if m:
        val = float(m.group(1))
        unit = m.group(2)
        result["duration_min"] = int(val * 60) if unit.startswith("h") else int(val)
        s = s[: m.start()] + " " + s[m.end():]
        low = s.lower()
    else:
        m = re.search(r"\b(\d+)\s*(hours?|hrs?)\b", low)
        if m:
            result["duration_min"] = int(float(m.group(1)) * 60)
            s = s[: m.start()] + " " + s[m.end():]
            low = s.lower()
        else:
            m = re.search(r"\b(\d+)\s*min\b", low)
            if m:
                result["duration_min"] = int(m.group(1))
                s = s[: m.start()] + " " + s[m.end():]
                low = s.lower()

    # --- time: "at 3pm", "3:30pm", "15:30", "at 9" ---
    m = re.search(r"\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", low)
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2) or 0)
        if m.group(3) == "pm" and hour < 12:
            hour += 12
        if m.group(3) == "am" and hour == 12:
            hour = 0
        result["time"] = (hour, minute)
        s = s[: m.start()] + " " + s[m.end():]
        low = s.lower()
    else:
        m = re.search(r"\b(?:at\s+)?(\d{1,2}):(\d{2})\b", low)
        if m:
            hour, minute = int(m.group(1)), int(m.group(2))
            if 0 <= hour <= 23 and 0 <= minute <= 59:
                result["time"] = (hour, minute)
                s = s[: m.start()] + " " + s[m.end():]
                low = s.lower()

    # --- date ---
    d = None
    if re.search(r"\btoday\b", low):
        d = base
        s = re.sub(r"\btoday\b", " ", s, flags=re.I)
    elif re.search(r"\btomorrow\b", low):
        d = base + timedelta(days=1)
        s = re.sub(r"\btomorrow\b", " ", s, flags=re.I)
    elif re.search(r"\bday after tomorrow\b", low):
        d = base + timedelta(days=2)
        s = re.sub(r"\bday after tomorrow\b", " ", s, flags=re.I)
    elif re.search(r"\bnext week\b", low):
        d = base + timedelta(days=7)
        s = re.sub(r"\bnext week\b", " ", s, flags=re.I)
    elif re.search(r"\bnext month\b", low):
        d = base + timedelta(days=30)
        s = re.sub(r"\bnext month\b", " ", s, flags=re.I)
    else:
        m = re.search(r"\bin\s+(\d+)\s+days?\b", low)
        if m:
            d = base + timedelta(days=int(m.group(1)))
            s = s[: m.start()] + " " + s[m.end():]
        else:
            m = re.search(r"\bnext\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", low)
            if m:
                d = _next_weekday(base, WEEKDAYS[m.group(1)], strict_next=True)
                s = s[: m.start()] + " " + s[m.end():]
            else:
                m = re.search(r"\bthis\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", low)
                if m:
                    d = _next_weekday(base, WEEKDAYS[m.group(1)], strict_next=False)
                    if d == base:
                        d = base
                    s = s[: m.start()] + " " + s[m.end():]
                else:
                    m = re.search(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", low)
                    if m:
                        d = _next_weekday(base, WEEKDAYS[m.group(1)], strict_next=False)
                        s = s[: m.start()] + " " + s[m.end():]
                    else:
                        m = re.search(
                            r"\b(\d{1,2})\s*(jan|january|feb|february|mar|march|apr|april|may|jun|june|jul|july|aug|august|sep|sept|september|oct|october|nov|november|dec|december)\b",
                            low)
                        if m:
                            day = int(m.group(1))
                            month = MONTHS[m.group(2)]
                            year = base.year
                            try:
                                cand = date(year, month, day)
                            except ValueError:
                                cand = None
                            if cand and cand < base:
                                cand = date(year + 1, month, day)
                            d = cand
                            s = s[: m.start()] + " " + s[m.end():]
    if d is not None:
        result["date"] = d
        low = s.lower()

    result["title"] = re.sub(r"\s+", " ", s).strip(" ,-")
    return result


def expand_recurrence(start: date, recurrence: str, count: int = 12) -> list[date]:
    """Expand a recurrence rule into the next `count` occurrence dates."""
    out = []
    cur = start
    for _ in range(count):
        out.append(cur)
        if recurrence == "daily":
            cur = cur + timedelta(days=1)
        elif recurrence == "weekdays":
            cur = cur + timedelta(days=1)
            while cur.weekday() >= 5:
                cur = cur + timedelta(days=1)
        elif recurrence == "weekly":
            cur = cur + timedelta(days=7)
        elif recurrence == "monthly":
            month = cur.month + 1
            year = cur.year + (month - 1) // 12
            month = (month - 1) % 12 + 1
            try:
                cur = date(year, month, cur.day)
            except ValueError:
                cur = date(year, month, 28)
        elif recurrence == "yearly":
            try:
                cur = date(cur.year + 1, cur.month, cur.day)
            except ValueError:
                cur = date(cur.year + 1, cur.month, 28)
        else:
            break
    return out


def human_when(d: date | None, t: tuple | None, base: date | None = None) -> str:
    """'Today 3:00 PM' style label for a date/time."""
    if d is None:
        return "No date"
    base = base or date.today()
    if d == base:
        day = "Today"
    elif d == base + timedelta(days=1):
        day = "Tomorrow"
    elif d == base - timedelta(days=1):
        day = "Yesterday"
    else:
        day = d.strftime("%a %d %b")
    if t:
        hh, mm = t
        ampm = "AM" if hh < 12 else "PM"
        h12 = hh % 12 or 12
        return f"{day} {h12}:{mm:02d} {ampm}"
    return day
