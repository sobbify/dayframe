import json, urllib.parse, urllib.request
from datetime import datetime, timedelta
from .config import CFG
from . import clock, db

CUR = "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,wind_direction_10m,surface_pressure,precipitation,cloud_cover,uv_index,weather_code"

def refresh():
    q = urllib.parse.urlencode({"latitude": CFG["lat"], "longitude": CFG["lon"], "timezone": CFG["timezone"],
        "current": CUR, "hourly": "temperature_2m,precipitation_probability,precipitation,weather_code",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,uv_index_max,sunrise,sunset",
        "forecast_days": 7})
    with urllib.request.urlopen("https://api.open-meteo.com/v1/forecast?" + q, timeout=5) as r:
        data = json.load(r)
    db.cache_set("weather", data)
    return data

def _load(force=False, cached=False):
    data, at = db.cache_get("weather")
    old = not at or clock.now() - datetime.fromisoformat(at) > timedelta(minutes=CFG["weather_minutes"])
    error = None
    if force or (old and not cached):
        try:
            data, at, old = refresh(), clock.iso(), False
        except Exception as e:
            error = f"Refresh failed: {e}"
    if data is None:
        raise RuntimeError(error or "No weather data")
    return data, {"retrieved_at": at, "stale": old, "error": error}

def current(force=False, cached=False):
    d, meta = _load(force, cached)
    return {**meta, "current": d["current"], "units": d["current_units"]}

def forecast(hours=24):
    d, meta = _load()
    h, start = d["hourly"], clock.now().strftime("%Y-%m-%dT%H:00")
    out = [dict(zip(h, v)) for v in zip(*h.values())]
    return {**meta, "hourly": [x for x in out if x["time"] >= start][:int(hours)]}

def daily(days=7):
    d, meta = _load()
    return {**meta, "daily": [dict(zip(d["daily"], v)) for v in zip(*d["daily"].values())][:int(days)]}

def sun():
    r = daily(7)
    today = str(clock.now().date())
    return {"stale": r["stale"], "sun": [{k: x[k] for k in ("time", "sunrise", "sunset")}
            for x in r["daily"] if x["time"] == today]}

def alerts():
    return {"alerts": [], "available": False, "note": "Open-Meteo forecast API supplies no official alerts."}
