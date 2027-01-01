import re, sqlite3
from . import clock, db

FIELDS = {"title", "content", "category", "tags", "expires_at", "source", "importance", "confirmed", "archived"}
LIVE = "archived=0 AND (expires_at IS NULL OR expires_at > ?)"

def _clean(data):
    bad = set(data) - FIELDS
    if bad: raise ValueError(f"Unknown fields: {sorted(bad)}")
    db.check(data)
    if data.get("expires_at"): data["expires_at"] = clock.normalize(data["expires_at"])
    return data

def save(content, title=None, **kw):
    if not isinstance(content, str) or not content.strip(): raise ValueError("Empty memory")
    d = _clean({"content": content, "title": title or content[:60], **kw})
    d["created_at"] = d["updated_at"] = clock.iso()
    i = db.run(f"INSERT INTO memories({','.join(d)}) VALUES({','.join('?' * len(d))})", list(d.values()))
    db.log("memory.save", i)
    return get(i)

def get(id):
    r = db.rows("SELECT * FROM memories WHERE id=?", (id,))
    if not r: raise KeyError(f"No memory {id}")
    return r[0]

def update(id, **kw):
    get(id)
    d = {**_clean(kw), "updated_at": clock.iso()}
    db.run(f"UPDATE memories SET {','.join(k + '=?' for k in d)} WHERE id=?", [*d.values(), id])
    return get(id)

def delete(id):
    get(id)
    db.run("DELETE FROM memories WHERE id=?", (id,))
    db.log("memory.delete", id)
    return {"deleted": id}

def list_(category=None, tag=None, limit=50):
    sql, args = f"SELECT * FROM memories WHERE {LIVE}", [clock.iso()]
    if category: sql, args = sql + " AND category=?", args + [category]
    if tag: sql, args = sql + " AND ','||replace(tags,' ','')||',' LIKE ?", args + [f"%,{tag},%"]
    return db.rows(sql + " ORDER BY importance DESC, updated_at DESC LIMIT ?", args + [int(limit)])

def search(query, limit=10):
    words = re.findall(r"\w+", query)[:12]
    if not words: return []
    try:
        return db.rows(f"SELECT m.* FROM memories_fts JOIN memories m ON m.id=memories_fts.rowid WHERE memories_fts MATCH ? AND {LIVE} ORDER BY rank LIMIT ?",
                       (" OR ".join(f'"{w}"' for w in words), clock.iso(), int(limit)))
    except sqlite3.OperationalError:
        return db.rows(f"SELECT * FROM memories WHERE (title||' '||content||' '||tags) LIKE ? AND {LIVE} LIMIT ?",
                       (f"%{words[0]}%", clock.iso(), int(limit)))

def related(id, limit=5):
    m = get(id)
    return [x for x in search(m["title"] + " " + m["tags"], limit + 1) if x["id"] != id][:limit]
