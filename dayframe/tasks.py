import calendar
from datetime import datetime, timedelta
from . import clock, db

FIELDS = {"title", "description", "status", "priority", "due_at", "category", "tags", "recurrence_rule", "parent_id"}
OPEN = "status IN('pending','in_progress')"

def _clean(d):
    bad = set(d) - FIELDS
    if bad: raise ValueError(f"Unknown fields: {sorted(bad)}")
    db.check(d)
    if d.get("due_at"): d["due_at"] = clock.normalize(d["due_at"])
    return d

def create(title, **kw):
    if not isinstance(title, str) or not title.strip(): raise ValueError("Empty title")
    d = _clean({"title": title, **kw})
    if d.get("recurrence_rule") and not d.get("due_at"): raise ValueError("Recurring tasks need due_at")
    d["created_at"] = d["updated_at"] = clock.iso()
    i = db.run(f"INSERT INTO tasks({','.join(d)}) VALUES({','.join('?' * len(d))})", list(d.values()))
    db.log("task.create", i)
    return get(i)

def get(id):
    r = db.rows("SELECT * FROM tasks WHERE id=?", (id,))
    if not r: raise KeyError(f"No task {id}")
    r[0]["memory_ids"] = [x["memory_id"] for x in db.rows("SELECT memory_id FROM task_memories WHERE task_id=?", (id,))]
    return r[0]

def update(id, **kw):
    get(id)
    d = {**_clean(kw), "updated_at": clock.iso()}
    if "due_at" in kw: d["reminded_at"] = None
    db.run(f"UPDATE tasks SET {','.join(k + '=?' for k in d)} WHERE id=?", [*d.values(), id])
    db.log("task.update", id)
    return get(id)

def _next(due, rule):
    d = datetime.fromisoformat(due)
    while True:
        if rule == "monthly":
            y, m = d.year + d.month // 12, d.month % 12 + 1
            d = d.replace(year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1]))
        else:
            d += timedelta(days=1 if rule == "daily" else 7)
        if d > clock.now(): return clock.iso(d)

def complete(id):
    t = get(id)
    if t["status"] == "completed": return t
    update(id, status="completed")
    if t["recurrence_rule"]:
        keep = {k: t[k] for k in FIELDS if k != "status"}
        create(**{**keep, "due_at": _next(t["due_at"], t["recurrence_rule"])})
    return get(id)

def delete(id):
    get(id)
    db.run("DELETE FROM tasks WHERE id=?", (id,))
    db.log("task.delete", id)
    return {"deleted": id}

def list_(status=None):
    where, args = ("status=?", (status,)) if status else (OPEN, ())
    return db.rows(f"SELECT * FROM tasks WHERE {where} ORDER BY due_at IS NULL, due_at", args)

def overdue():
    return db.rows(f"SELECT * FROM tasks WHERE {OPEN} AND due_at < ? ORDER BY due_at", (clock.iso(),))

def upcoming(days=7):
    return db.rows(f"SELECT * FROM tasks WHERE {OPEN} AND due_at BETWEEN ? AND ? ORDER BY due_at",
                   (clock.iso(), clock.iso(clock.now() + timedelta(days=int(days)))))

def attach(task_id, memory_id):
    db.run("INSERT OR IGNORE INTO task_memories VALUES(?,?)", (task_id, memory_id))
    return get(task_id)
