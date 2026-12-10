import hashlib
import json
import logging
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from core.config import validate_startup

settings = validate_startup()
logging.basicConfig(level=settings.log_level,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("prism")
for warning in settings.warnings:
    logger.warning("configuration: %s", warning)

from route.routes import router  # noqa: E402  (after configuration validation)
from phase2.shadow_api.routes import router as experimental_shadow_router  # noqa: E402

app = FastAPI(title="PRISM Backend", version="1.0.0-deployment")
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(set(settings.cors_origins + [
        "http://localhost:5173", "http://localhost:5174",
        "http://127.0.0.1:5173", "http://127.0.0.1:5174",
    ])) if not settings.is_production else settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    response = await call_next(request)
    response.headers["x-request-id"] = request_id
    return response


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception):
    # Never echo exception text (it may contain document content or SQL).
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


app.include_router(router)
app.include_router(experimental_shadow_router)

BACKEND = Path(__file__).resolve().parent
ACTIVE_ARTIFACTS = BACKEND / "scoring" / "artifacts"


def _artifact_check() -> dict:
    manifest = json.loads((ACTIVE_ARTIFACTS / "manifest.json").read_text(encoding="utf-8-sig"))
    for name, expected in manifest["artifacts"].items():
        actual = hashlib.sha256((ACTIVE_ARTIFACTS / name).read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError(f"artifact hash mismatch: {name}")
    scorecard = BACKEND / "phase2" / "outputs" / "phase2f" / "frozen_shadow_scorecard.json"
    if not scorecard.exists():
        raise RuntimeError("frozen shadow scorecard missing")
    return {"scorecard_artifacts": "verified", "model_version": manifest.get("model_version")}


def _database_check() -> dict:
    from sqlalchemy import text
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from database.db import engine
    head = ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini"))).get_current_head()
    with engine.connect() as connection:
        current = connection.execute(text("SELECT version_num FROM prism.alembic_version")).scalar()
    if current != head:
        raise RuntimeError(f"database migration {current} is not at head {head}")
    return {"database": "connected", "migration": current}


@app.get("/health", tags=["Operations"])
def health():
    """Liveness: the process is up. Does not touch dependencies."""
    return {"status": "ok", "service": "prism-backend"}


@app.get("/ready", tags=["Operations"])
def ready():
    """Readiness: database reachable and migrated to head; active model artefacts verified."""
    detail, problems = {"env": settings.env}, []
    for check in (_database_check, _artifact_check):
        try:
            detail.update(check())
        except Exception as exc:  # report the failing dependency without internals
            problems.append(f"{check.__name__.strip('_')}: {type(exc).__name__}: {str(exc)[:160]}")
    if problems:
        raise HTTPException(status_code=503, detail={"status": "not_ready", "problems": problems})
    return {"status": "ready", **detail}


if settings.phase4_demo:
    from phase4.demo_api import router as phase4_demo_router, readiness as phase4_readiness

    app.include_router(phase4_demo_router)

    @app.get("/phase4/ready", tags=["Operations"])
    def phase4_ready():
        is_ready, detail = phase4_readiness()
        if not is_ready:
            raise HTTPException(status_code=503, detail=detail)
        return {"status": "ready", **detail}


@app.get("/")
def home():
    return {"message": "PRISM API is live"}
