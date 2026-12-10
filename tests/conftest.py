"""Root-level unit tests import both `backend.<module>` and backend-internal absolute imports."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "backend"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
# These tests never touch a database; a placeholder URL lets backend modules import.
os.environ.setdefault("PRISM_DATABASE_URL", "postgresql://unused:unused@127.0.0.1:1/unused")
