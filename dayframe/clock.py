import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from .config import CFG

TZ = ZoneInfo(CFG["timezone"])  # explicit: proot is often left on UTC
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()

def now(): return datetime.now(TZ)
def iso(d=None): return (d or now()).isoformat(timespec="seconds")

def normalize(value):
    d = datetime.fromisoformat(value)
    return iso(d.astimezone(TZ) if d.tzinfo else d.replace(tzinfo=TZ))

def info():
    n = now()
    return {"iso": iso(n), "unix": int(n.timestamp()), "date": str(n.date()),
            "time": n.strftime("%H:%M"), "day": n.strftime("%A"), "timezone": CFG["timezone"]}

WHEN = re.compile(r"\b(?:(?:on|by)\s+)?(today|tomorrow|\d{4}-\d\d-\d\d|" + "|".join(DAYS) +
                  r")\b|\bin (\d+) (minute|hour|day|week)s?\b", re.I)
AT = re.compile(r"\b(?:at\s+)?(\d{1,2})(?::(\d\d))?\s*(am|pm)\b|\bat\s+(\d{1,2}):(\d\d)\b", re.I)

def parse(text):
    """Return (due_iso or None, text without the date). Raise ValueError if ambiguous."""
    d, t, n = WHEN.search(text), AT.search(text), now()
    if re.search(r"\b(at \d{1,2}(?![\d:]| ?[ap]m)|tonight|later|soon|next week|evening|morning)\b", text, re.I):
        raise ValueError("Ambiguous time. Give a date and a time like 'tomorrow at 5 PM'.")
    if not d and not t:
        return None, text
    rest = AT.sub("", WHEN.sub("", text)).strip(" ,.")
    if d and d[2]:
        return iso(n + timedelta(**{d[3].lower() + "s": int(d[2])})), rest
    if not t:
        raise ValueError("What time? For example: 'at 5 PM'.")
    if t[4]:
        h, m = int(t[4]), int(t[5])
        if 1 <= h <= 12 and not t[4].startswith("0"):
            raise ValueError("AM or PM?")
    else:
        h, m = int(t[1]) % 12 + (12 if t[3].lower() == "pm" else 0), int(t[2] or 0)
    day, word = n.date(), d[1].lower() if d else None
    if word == "tomorrow": day += timedelta(days=1)
    elif word in DAYS: day += timedelta(days=(DAYS.index(word) - n.weekday()) % 7 or 7)
    elif word and word != "today": day = datetime.fromisoformat(word).date()
    due = datetime(day.year, day.month, day.day, h, m, tzinfo=TZ)
    if due <= n:
        if d: raise ValueError("That time has already passed.")
        due += timedelta(days=1)
    return iso(due), rest
