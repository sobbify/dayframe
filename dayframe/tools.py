"""Provider-independent tool layer."""
from . import clock, db, memory, tasks, weather

def safe(fn):
    try: return fn()
    except Exception as e: return {"unavailable": str(e)}

def context(query=""):
    def short(items): return [{k: t[k] for k in ("id", "title", "due_at", "priority")} for t in items[:8]]
    found = memory.search(query, 5) if query else memory.list_(limit=5)
    return {"time": clock.info(), "weather": safe(lambda: weather.current(cached=True)),
            "upcoming": short(tasks.upcoming()), "overdue": short(tasks.overdue()),
            "memories": [{**{k: m[k] for k in ("id", "title", "category", "confirmed", "created_at")}, "content": m["content"][:300]} for m in found],
            "projects": [m["title"] for m in memory.list_(category="project", limit=8)],
            "recent_activity": activity(8)}

def activity(limit=20):
    return db.rows("SELECT at,action,detail FROM activity ORDER BY id DESC LIMIT ?", (int(limit),))

# Unconfirmed unless the bridge says the user explicitly asked to remember it.
def save_memory(content, title=None, category="general", tags="", expires_at=None, user_stated=False):
    return memory.save(content, title, category=category, tags=tags, expires_at=expires_at, source="user" if user_stated is True else "agent", confirmed=int(user_stated is True))

def update_memory(id, **changes):
    changes.pop("source", None)
    return memory.update(id, **{**changes, "confirmed": 0})

def _confirmed(fn, id, confirm):
    if confirm is not True: raise PermissionError("Destructive action: ask the user, then pass confirm=true")
    return fn(id)

TOOLS = {
    "get_current_time": clock.info,
    "get_current_date": lambda: {k: clock.info()[k] for k in ("date", "day")},
    "get_timezone": lambda: {"timezone": clock.info()["timezone"]},
    "get_sunrise_sunset": weather.sun,
    "get_weather": weather.current, "get_forecast": weather.forecast,
    "get_daily_forecast": weather.daily, "get_weather_alerts": weather.alerts,
    "save_memory": save_memory, "search_memory": memory.search, "get_memory": memory.get,
    "update_memory": update_memory,
    "delete_memory": lambda id, confirm=False: _confirmed(memory.delete, id, confirm),
    "create_task": tasks.create, "list_tasks": tasks.list_, "update_task": tasks.update,
    "complete_task": tasks.complete,
    "delete_task": lambda id, confirm=False: _confirmed(tasks.delete, id, confirm),
    "get_overdue_tasks": tasks.overdue, "get_upcoming_tasks": tasks.upcoming,
    "get_daily_context": context,
    "get_project_context": lambda name: {"memories": memory.search(name),
        "tasks": [t for t in tasks.list_() if name.lower() in f"{t['title']} {t['category']} {t['tags']}".lower()]},
    "get_user_preferences": lambda: [m for m in memory.list_(category="preference") if m["confirmed"]],
    "get_recent_activity": activity,
}

def call(name, args):
    try:
        if name not in TOOLS: raise KeyError(f"Unknown tool {name}")
        return {"success": True, "data": TOOLS[name](**args)}
    except Exception as e:
        return {"success": False, "error": {"type": type(e).__name__, "message": str(e)}}
