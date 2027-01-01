import sys
if sys.version_info < (3, 11): sys.exit("Python 3.11+ required")
from dayframe.config import CFG, FILE
from dayframe import db, weather
db.migrate()
try: weather.refresh(); print("Weather test: OK")
except Exception as e: print("Weather test failed:", e)
print(f"Config and API key: {FILE}\nAPI: http://127.0.0.1:{CFG['port']}  (docs at /docs need the key header)")
