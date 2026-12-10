"""Start a local, embedded PostgreSQL for development on machines without a PostgreSQL install.

Requires the dev requirements (pgserver). Data persists in ./.local-postgres.
Prints the PRISM_DATABASE_URL to put in backend/.env, then keeps running until Ctrl+C.
This is a convenience for evaluation only; use a managed PostgreSQL or docker compose for real deployments.
"""
import signal
import sys
import time
from pathlib import Path

import pgserver
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

data = Path(__file__).resolve().parents[1] / ".local-postgres"
data.mkdir(exist_ok=True)
server = pgserver.get_server(str(data), cleanup_mode="stop")
admin = create_engine(server.get_uri(), isolation_level="AUTOCOMMIT")
with admin.connect() as c:
    if not c.execute(text("SELECT 1 FROM pg_database WHERE datname='prism'")).scalar():
        c.execute(text("CREATE DATABASE prism"))
url = make_url(server.get_uri()).set(database="prism").render_as_string(hide_password=False)
print(f"PRISM_DATABASE_URL={url}", flush=True)
print("Embedded PostgreSQL is running. Press Ctrl+C to stop.", flush=True)
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
try:
    while True:
        time.sleep(3600)
except KeyboardInterrupt:
    pass
finally:
    server.cleanup()
