import logging, shutil, subprocess, threading, time
from . import clock, db, tasks, weather

TERMUX = "/data/data/com.termux/files/usr/bin/termux-notification"

def notify(title, text):
    exe = shutil.which("termux-notification") or TERMUX
    try:
        subprocess.run([exe, "--title", title, "--content", text], timeout=10, check=True)
        return True
    except Exception as e:
        logging.warning("Notification failed: %s", e)
        return False

def tick():
    for t in tasks.overdue():
        if not t["reminded_at"] and notify("DAYFRAME reminder", t["title"]):
            db.run("UPDATE tasks SET reminded_at=? WHERE id=?", (clock.iso(), t["id"]))
    weather._load()  # refreshes only when the cache is old
    today = str(clock.now().date())
    if db.cache_get("daily")[0] != today:
        db.run("DELETE FROM memories WHERE expires_at < ?", (clock.iso(),))
        db.run("PRAGMA optimize")
        db.backup()
        for old in sorted(db.PATH.parent.glob("backup-*.db"))[:-7]: old.unlink()
        notify("DAYFRAME today", f"{len(tasks.upcoming(1))} due soon, {len(tasks.overdue())} overdue")
        db.cache_set("daily", today)

def start():
    def loop():
        while True:  # state lives in SQLite, so missed jobs run after a restart
            try: tick()
            except Exception: logging.exception("Scheduler")
            time.sleep(60)
    threading.Thread(target=loop, daemon=True).start()
