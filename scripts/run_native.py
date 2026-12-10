"""Start PRISM without Docker: database, backend API and web UI, in one window.

Used by scripts/start_native.ps1 and scripts/start_native.sh. Run with the project's
virtual-environment Python from the repository root.

* Database: when PRISM_DATABASE_URL in backend/.env is "embedded", an embedded
  PostgreSQL (pgserver, no administrator rights needed) is started with its data in
  ./.local-postgres. Any other value is used as a normal PostgreSQL URL.
* Migrations run before the API starts.
* Ctrl+C stops everything.

    python scripts/run_native.py                 # start everything
    python scripts/run_native.py --migrate-only  # create/upgrade the database and exit
    python scripts/run_native.py --migrate-only --seed-admin
    python scripts/run_native.py --print-database-url
    python scripts/run_native.py manage list       # user administration (scripts/manage_users.py)
    python scripts/run_native.py purge --dry-run   # retention clean-up (scripts/purge_expired.py)
"""
from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
EMBEDDED_DATA = ROOT / ".local-postgres"


def read_env_file() -> dict:
    values = {}
    env_file = BACKEND / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    return values


def start_embedded_postgres():
    import pgserver
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    EMBEDDED_DATA.mkdir(exist_ok=True)
    try:
        server = pgserver.get_server(str(EMBEDDED_DATA), cleanup_mode="stop")
    except subprocess.TimeoutExpired:
        # After an unclean stop PostgreSQL first replays its log, which can take longer than
        # pgserver's fixed 10-second start timeout. The server keeps starting; try again.
        print("PostgreSQL is recovering from an unclean stop; waiting...", flush=True)
        time.sleep(20)
        server = pgserver.get_server(str(EMBEDDED_DATA), cleanup_mode="stop")
    admin = create_engine(server.get_uri(), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        if not connection.execute(text("SELECT 1 FROM pg_database WHERE datname='prism'")).scalar():
            connection.execute(text("CREATE DATABASE prism"))
    admin.dispose()
    return server, make_url(server.get_uri()).set(database="prism").render_as_string(hide_password=False)


def port_in_use(port: int) -> bool:
    import socket
    for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        with socket.socket(family, socket.SOCK_STREAM) as probe:
            probe.settimeout(1)
            try:
                if probe.connect_ex((address, port)) == 0:
                    return True
            except OSError:
                pass
    return False


def wait_for(url: str, seconds: int) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(1)
    return False


def resolve_database():
    """(embedded server or None, database URL) from the environment or backend/.env."""
    url = os.getenv("PRISM_DATABASE_URL") or read_env_file().get("PRISM_DATABASE_URL", "")
    if url in ("", "embedded"):
        return start_embedded_postgres()
    return None, url


def backend_script(module: str, arguments: list[str]) -> int:
    """Run a backend admin script (backend/scripts/...) against this installation's database."""
    server, url = resolve_database()
    try:
        return subprocess.run([sys.executable, "-m", module, *arguments], cwd=BACKEND,
                              env={**os.environ, "PRISM_DATABASE_URL": url}).returncode
    finally:
        if server:
            server.cleanup()


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["manage"]:
        return backend_script("scripts.manage_users", argv[1:])
    if argv[:1] == ["purge"]:
        return backend_script("scripts.purge_expired", argv[1:])
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--migrate-only", action="store_true")
    p.add_argument("--print-database-url", action="store_true")
    p.add_argument("--seed-admin", action="store_true",
                   help="after migrating, create the administrator from PRISM_ADMIN_* in backend/.env")
    p.add_argument("--api-port", type=int, default=int(os.getenv("PRISM_API_PORT", "8000")))
    p.add_argument("--web-port", type=int, default=int(os.getenv("PRISM_WEB_PORT", "8080")))
    p.add_argument("--web-host", default=os.getenv("PRISM_WEB_HOST", "0.0.0.0"),
                   help="0.0.0.0 = reachable from other computers; 127.0.0.1 = this computer only")
    args = p.parse_args(argv)

    if not (args.migrate_only or args.print_database_url):
        busy = [port for port in (args.api_port, args.web_port) if port_in_use(port)]
        if busy:
            print(f"Port(s) {', '.join(map(str, busy))} already in use (another PRISM, or Docker?). "
                  "Stop it, or choose other ports: --api-port / --web-port.", file=sys.stderr)
            return 1
    env = dict(os.environ)
    server, database_url = resolve_database()
    if server:
        print("Embedded PostgreSQL started (data in .local-postgres)", flush=True)
    env["PRISM_DATABASE_URL"] = database_url
    if args.print_database_url:
        print(database_url)
        if server:
            server.cleanup()
        return 0

    children = []
    try:
        print("Applying database migrations...", flush=True)
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True)
        if args.seed_admin:
            subprocess.run([sys.executable, "-m", "scripts.manage_users", "seed-admin"], cwd=BACKEND, env=env, check=True)
        if args.migrate_only:
            print("Database is up to date.")
            return 0
        api = f"http://127.0.0.1:{args.api_port}"
        log = open(ROOT / "backend" / "backend.log", "a", encoding="utf-8")
        children.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1",
                                          "--port", str(args.api_port)], cwd=BACKEND, env=env,
                                         stdout=log, stderr=subprocess.STDOUT))
        if not wait_for(api + "/ready", 120):
            print("The backend did not become ready. See backend/backend.log", file=sys.stderr)
            return 1
        children.append(subprocess.Popen([sys.executable, str(ROOT / "scripts" / "serve_web.py"), "--backend", api,
                                          "--host", args.web_host, "--port", str(args.web_port)], cwd=ROOT, env=env))
        if not wait_for(f"http://127.0.0.1:{args.web_port}/api/health", 30):
            print("The web server did not start.", file=sys.stderr)
            return 1
        print("\nPRISM is running.")
        print(f"  Open:   http://localhost:{args.web_port}   (from other computers: http://<this-computer's-IP>:{args.web_port})")
        print("  Logs:   backend/backend.log")
        print("  Stop:   press Ctrl+C in this window\n", flush=True)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        while all(child.poll() is None for child in children):
            time.sleep(2)
        print("A PRISM process stopped unexpectedly. See backend/backend.log", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()
        if server:
            server.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
