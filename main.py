import logging, sys
from logging.handlers import RotatingFileHandler
from dayframe.config import CFG, HOME
from dayframe import db

db.migrate()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
    handlers=[RotatingFileHandler(HOME / "dayframe.log", maxBytes=500_000, backupCount=2)])

if sys.argv[1:] == ["serve"]:
    import uvicorn
    from dayframe.api import create_app
    host = "0.0.0.0" if CFG["allow_lan"] else "127.0.0.1"
    uvicorn.run(create_app(), host=host, port=CFG["port"])
else:
    from dayframe.cli import repl
    repl()
