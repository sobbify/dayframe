import json, sqlite3
from contextlib import contextmanager
from .config import HOME
from . import clock

PATH = HOME / "dayframe.db"
SCHEMA = """
CREATE TABLE tasks(id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT DEFAULT '',
 status TEXT DEFAULT 'pending' CHECK(status IN('pending','in_progress','completed','archived')),
 priority TEXT DEFAULT 'normal' CHECK(priority IN('low','normal','high','urgent')),
 created_at TEXT, updated_at TEXT, due_at TEXT, category TEXT DEFAULT '', tags TEXT DEFAULT '',
 recurrence_rule TEXT CHECK(recurrence_rule IN('daily','weekly','monthly')),
 parent_id INTEGER REFERENCES tasks(id) ON DELETE CASCADE, reminded_at TEXT);
CREATE TABLE memories(id INTEGER PRIMARY KEY, title TEXT NOT NULL, content TEXT NOT NULL,
 category TEXT DEFAULT 'general', tags TEXT DEFAULT '', created_at TEXT, updated_at TEXT,
 expires_at TEXT, source TEXT DEFAULT 'user', importance INTEGER DEFAULT 3,
 confirmed INTEGER DEFAULT 0, archived INTEGER DEFAULT 0);
CREATE TABLE task_memories(task_id INTEGER REFERENCES tasks(id) ON DELETE CASCADE,
 memory_id INTEGER REFERENCES memories(id) ON DELETE CASCADE, PRIMARY KEY(task_id,memory_id));
CREATE TABLE kv(key TEXT PRIMARY KEY, value TEXT, at TEXT);
CREATE TABLE activity(id INTEGER PRIMARY KEY, at TEXT, action TEXT, detail TEXT);
"""
FTS = """
CREATE VIRTUAL TABLE memories_fts USING fts5(title,content,tags,content=memories,content_rowid=id);
CREATE TRIGGER m_ai AFTER INSERT ON memories BEGIN
 INSERT INTO memories_fts(rowid,title,content,tags) VALUES(new.id,new.title,new.content,new.tags); END;
CREATE TRIGGER m_ad AFTER DELETE ON memories BEGIN
 INSERT INTO memories_fts(memories_fts,rowid,title,content,tags) VALUES('delete',old.id,old.title,old.content,old.tags); END;
CREATE TRIGGER m_au AFTER UPDATE ON memories BEGIN
 INSERT INTO memories_fts(memories_fts,rowid,title,content,tags) VALUES('delete',old.id,old.title,old.content,old.tags);
 INSERT INTO memories_fts(rowid,title,content,tags) VALUES(new.id,new.title,new.content,new.tags); END;
"""

INTS = {"importance", "confirmed", "archived", "parent_id"}
NULLABLE = {"due_at", "expires_at", "recurrence_rule", "parent_id"}

def check(d):
    for k, v in d.items():
        if v is None and k in NULLABLE: continue
        if not isinstance(v, int if k in INTS else str):
            raise ValueError(f"{k} must be {'an integer' if k in INTS else 'text'}")

@contextmanager
def connect():
    c = sqlite3.connect(PATH, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        with c:
            yield c
    finally:
        c.close()

def migrate():
    with connect() as c:
        c.execute("PRAGMA journal_mode=WAL")
        if c.execute("PRAGMA user_version").fetchone()[0] < 1:
            c.executescript("BEGIN;" + SCHEMA + "PRAGMA user_version=1;COMMIT;")
            try:
                c.executescript("BEGIN;" + FTS + "COMMIT;")
            except sqlite3.OperationalError:
                c.rollback()  # no FTS5: search falls back to LIKE

def rows(sql, args=()):
    with connect() as c:
        return [dict(r) for r in c.execute(sql, args)]

def run(sql, args=()):
    with connect() as c:
        return c.execute(sql, args).lastrowid

def log(action, detail=""):
    run("INSERT INTO activity(at,action,detail) VALUES(?,?,?)", (clock.iso(), action, str(detail)[:200]))

def cache_set(key, value):
    run("INSERT OR REPLACE INTO kv VALUES(?,?,?)", (key, json.dumps(value), clock.iso()))

def cache_get(key):
    r = rows("SELECT * FROM kv WHERE key=?", (key,))
    return (json.loads(r[0]["value"]), r[0]["at"]) if r else (None, None)

def backup():
    dest = HOME / f"backup-{clock.now():%Y%m%d-%H%M%S}.db"
    with connect() as src:
        out = sqlite3.connect(dest)
        src.backup(out)
        out.close()
    dest.chmod(0o600)
    return str(dest)

def export():
    return {t: rows(f"SELECT * FROM {t}") for t in ("tasks", "memories", "task_memories")}
