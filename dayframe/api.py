import hmac, logging, sqlite3, time
from collections import defaultdict, deque
from fastapi import FastAPI, Request, Body
from fastapi.responses import JSONResponse
from .config import CFG
from . import clock, db, memory, scheduler, tasks, tools, weather

def fail(code, msg):
    return JSONResponse({"success": False, "error": {"message": msg}}, code)

def ok(data): return {"success": True, "data": data}

def create_app():
    app, hits = FastAPI(title="DAYFRAME CORE"), defaultdict(deque)

    @app.middleware("http")
    async def guard(req: Request, call_next):
        ip, now = req.client.host if req.client else "?", time.monotonic()
        q = hits[ip]
        while q and now - q[0] > 60: q.popleft()
        if len(q) >= CFG["rate_per_minute"]: return fail(429, "Rate limit")
        q.append(now)
        key = req.headers.get("x-api-key", "")
        if req.url.path != "/health" and not hmac.compare_digest(key.encode(), CFG["api_key"].encode()):
            return fail(401, "Missing or wrong X-API-Key")
        res = await call_next(req)
        logging.info("%s %s %s %s", ip, req.method, req.url.path, res.status_code)
        return res

    for exc, code in ((KeyError, 404), (ValueError, 422), (TypeError, 422), (RuntimeError, 503), (sqlite3.IntegrityError, 422)):
        app.add_exception_handler(exc, lambda r, e, code=code: fail(code, str(e)))

    app.get("/health")(lambda: ok("up"))
    app.get("/time")(lambda: ok(clock.info()))
    @app.get("/weather")
    def get_weather(refresh: bool = False): return ok(weather.current(refresh))
    app.get("/weather/forecast")(lambda hours=24: ok(weather.forecast(hours)))
    app.get("/tasks")(lambda status=None: ok(tasks.list_(status)))
    app.get("/memories")(lambda category=None, tag=None: ok(memory.list_(category, tag)))
    app.get("/memories/search")(lambda q: ok(memory.search(q)))
    app.get("/agent/context")(lambda q="": ok(tools.context(q)))
    app.get("/agent/activity")(lambda: ok(tools.activity()))

    for base, mod, make in (("/tasks", tasks, tasks.create), ("/memories", memory, memory.save)):
        def routes(base=base, mod=mod, make=make):
            @app.post(base)
            def create(body: dict = Body(...)): return ok(make(**body))
            @app.get(base + "/{id}")
            def read(id: int): return ok(mod.get(id))
            @app.patch(base + "/{id}")
            def patch(id: int, body: dict = Body(...)): return ok(mod.update(id, **body))
            @app.delete(base + "/{id}")
            def remove(id: int): return ok(mod.delete(id))
        routes()

    @app.post("/agent/tools/{name}")
    def tool(name: str, body: dict = Body(default={})): return tools.call(name, body)

    scheduler.start()
    return app
