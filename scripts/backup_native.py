"""Back up or restore a native (no-Docker) PRISM installation: database + uploaded documents.

Run with the project's virtual-environment Python from the repository root:
    .venv/Scripts/python scripts/backup_native.py backup            # -> backups/<time>/
    .venv/Scripts/python scripts/backup_native.py restore backups/20261210-153000

Stop PRISM (Ctrl+C in its window) before restoring. With the embedded database the
backup also works while PRISM is stopped. backend/.env is NOT copied: keep your own safe
copy. Without the same PRISM_DOCUMENT_ENCRYPTION_KEY the documents cannot be read; without
the same PRISM_SECRET_KEY every authenticator has to be set up again.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from run_native import read_env_file, resolve_database  # noqa: E402


def pg_tool(name: str) -> str:
    try:
        import pgserver
        bundled = Path(pgserver.__file__).parent / "pginstall" / "bin" / (name + (".exe" if os.name == "nt" else ""))
        if bundled.exists():
            return str(bundled)
    except ImportError:
        pass
    found = shutil.which(name)
    if not found:
        raise SystemExit(f"{name} not found. Install the PostgreSQL client tools, or use the embedded database.")
    return found


def documents_root() -> Path:
    configured = os.getenv("PRISM_DOCUMENT_STORAGE_ROOT") or read_env_file().get("PRISM_DOCUMENT_STORAGE_ROOT")
    return Path(configured) if configured else ROOT / "backend" / "storage"


def libpq_url(url: str) -> str:
    return url.replace("postgresql+psycopg2://", "postgresql://").replace("postgresql+psycopg://", "postgresql://")


def backup() -> Path:
    target = ROOT / "backups" / datetime.now().strftime("%Y%m%d-%H%M%S")
    target.mkdir(parents=True)
    server, url = resolve_database()
    try:
        subprocess.run([pg_tool("pg_dump"), "-Fc", "-f", str(target / "prism.dump"), "-d", libpq_url(url)], check=True)
    finally:
        if server:
            server.cleanup()
    docs = documents_root()
    with tarfile.open(target / "documents.tar.gz", "w:gz") as archive:
        if docs.exists():
            archive.add(docs, arcname="documents")
    for item in sorted(target.iterdir()):
        print(f"  OK  {item.name}  {item.stat().st_size:,} bytes")
    print(f"Backup written to {target}. Copy it to another disk. Keep backend/.env separately and privately.")
    return target


def restore(source: Path) -> None:
    dump, archive = source / "prism.dump", source / "documents.tar.gz"
    if not (dump.is_file() and archive.is_file()):
        raise SystemExit(f"{source} must contain prism.dump and documents.tar.gz")
    server, url = resolve_database()
    try:
        subprocess.run([pg_tool("pg_restore"), "--clean", "--if-exists", "--no-owner", "--single-transaction",
                        "-d", libpq_url(url), str(dump)], check=True)
    finally:
        if server:
            server.cleanup()
    docs = documents_root()
    if docs.exists():
        shutil.rmtree(docs)
    docs.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        members = [m for m in tar.getmembers() if m.name == "documents" or m.name.startswith("documents/")]
        tar.extractall(docs.parent, members=members, filter="data")
    if docs.parent / "documents" != docs:
        (docs.parent / "documents").rename(docs)
    print(f"Restored database and documents from {source}. Start PRISM and run scripts/verify.")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("backup")
    r = sub.add_parser("restore")
    r.add_argument("folder", type=Path)
    args = p.parse_args(argv)
    if args.command == "backup":
        backup()
    else:
        restore(args.folder)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
