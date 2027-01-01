import json, os, secrets
from pathlib import Path

HOME = Path(os.environ.get("DAYFRAME_HOME", Path.home() / ".dayframe"))
FILE = HOME / "config.json"
DEFAULTS = {"host": "127.0.0.1", "port": 8765, "allow_lan": False,
            "lat": 22.3072, "lon": 73.1812, "place": "Vadodara, India",
            "timezone": "Asia/Kolkata", "weather_minutes": 30, "rate_per_minute": 120}

def load():
    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    cfg = dict(DEFAULTS)
    if FILE.exists():
        cfg.update(json.loads(FILE.read_text()))
    if not cfg.get("api_key"):
        cfg["api_key"] = secrets.token_urlsafe(32)
        FILE.write_text(json.dumps(cfg, indent=2))
        FILE.chmod(0o600)
    return cfg

CFG = load()
