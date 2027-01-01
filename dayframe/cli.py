import json, re, shlex
from . import clock, db, memory, tasks, tools, weather

HELP = """time | weather | forecast | context | status | export | backup | exit
tasks | tasks add <text [tomorrow at 5 PM]> | tasks complete <id> | tasks overdue
memory save <text> | memory search <words> | memory list
Also: 'remind me tomorrow at 5 PM to ...', 'remember that ...', "what's overdue?" """

def show(items):
    for x in items:
        print(f"#{x['id']} {x['title']}" + (f"  [due {x['due_at'][:16]}]" if x.get("due_at") else ""))
    if not items: print("Nothing found.")

def add(text):
    due, title = clock.parse(text)
    show([tasks.create(re.sub(r"^to ", "", title), due_at=due)])

def remember(text):
    cat = "preference" if re.search(r"\bI (prefer|like)\b", text) else "project" if "project" in text.lower() else "general"
    show([memory.save(text, category=cat, confirmed=1)])

def handle(line):
    low = line.lower().rstrip("?. ")
    if m := re.match(r"(?:remind me|tasks add) (.+)", line, re.I): add(m[1])
    elif m := re.match(r"(?:remember that|remember|save this idea:|memory save) (.+)", line, re.I): remember(m[1])
    elif m := re.match(r"memory search (.+)", line, re.I): show(memory.search(m[1]))
    elif low == "memory list": show(memory.list_())
    elif m := re.match(r"tasks complete (\d+)$", low): show([tasks.complete(int(m[1]))])
    elif m := re.match(r"mark (?:the )?(.+?) as (?:complete|done)$", low):
        hits = [t for t in tasks.list_() if m[1] in t["title"].lower()]
        if len(hits) == 1: show([tasks.complete(hits[0]["id"])])
        else: print("Which one? Use: tasks complete <id>"); show(hits)
    elif low in ("tasks overdue", "what's overdue", "whats overdue"): show(tasks.overdue())
    elif low in ("tasks", "show me all unfinished projects", "show me all unfinished tasks"): show(tasks.list_())
    elif low == "time": print(clock.info())
    elif low == "weather": print(json.dumps(weather.current(), indent=2))
    elif low == "forecast": print(json.dumps(weather.forecast(12), indent=2))
    elif low == "context": print(json.dumps(tools.context(), indent=2))
    elif low == "status": status()
    elif low == "backup": print(db.backup())
    elif low == "export": print(json.dumps(db.export(), indent=2))
    else: print(HELP)

def status():
    n = clock.now()
    print(f"\nDAYFRAME CORE\n{n:%H:%M | %A}")
    try:
        w = weather.current()
        print(f"Weather: {w['current']['temperature_2m']}°C, code {w['current']['weather_code']}" + (" (STALE)" if w["stale"] else ""))
    except Exception as e: print("Weather unavailable:", e)
    print(f"Pending tasks: {len(tasks.list_())}\nOverdue tasks: {len(tasks.overdue())}\n")

def repl():
    status()
    while True:
        try: line = input("dayframe> ").strip()
        except (EOFError, KeyboardInterrupt): break
        if line == "exit": break
        try:
            if line: handle(line)
        except Exception as e: print("Error:", e)
