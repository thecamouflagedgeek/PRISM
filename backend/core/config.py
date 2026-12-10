"""Central, validated runtime configuration for the PRISM backend.

Every environment variable the backend reads is declared here, so that
``.env.example`` and this module stay the single source of truth. Values are
read from the process environment (``backend/.env`` is loaded by
``database.db`` for local development; containers pass real env vars).

``validate_startup()`` fails fast with an explicit message when a production
deployment is misconfigured, instead of silently degrading.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

TRUE_VALUES = {"1", "true", "yes", "on"}

# Load backend/.env (if present) before anything reads the environment. Real
# environment variables always win over the file (override=False), so
# containers and CI are unaffected.
if os.getenv("PRISM_SKIP_DOTENV", "").lower() not in TRUE_VALUES:  # the test harness sets this
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)

TRUE ={"1", "true", "yes", "on"}
VALID_ENVS = {"development", "test", "demo", "production"}


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    return default if value is None else value.strip().lower() in TRUE


def _list(name: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, "").split(",") if item.strip()]


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer") from exc


class ConfigurationError(RuntimeError):
    """Raised when the deployment configuration is unsafe or incomplete."""


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str | None
    sql_echo: bool
    cors_origins: list[str]
    lender_phones: list[str]
    default_country_code: str
    otp_provider: str
    otp_logging: bool
    otp_ttl_minutes: int
    otp_max_attempts: int
    otp_resend_cooldown_seconds: int
    otp_max_per_hour: int
    session_ttl_minutes: int
    document_storage_root: str | None
    document_encryption_key: str | None
    document_retention_days: int
    account_reference_salt: str | None
    demo_fixtures: bool
    experimental_shadow_scoring: bool
    phase4_demo: bool
    twilio_account_sid: str | None
    twilio_auth_token: str | None
    twilio_from_number: str | None
    log_level: str
    warnings: list[str] = field(default_factory=list)

    @property
    def is_production(self) -> bool:
        return self.env == "production"


def load_settings() -> Settings:
    env = os.getenv("PRISM_ENV", "development").strip().lower()
    return Settings(
        env=env,
        database_url=os.getenv("PRISM_DATABASE_URL"),
        sql_echo=_bool("PRISM_SQL_ECHO"),
        cors_origins=_list("PRISM_CORS_ORIGINS"),
        lender_phones=_list("PRISM_LENDER_PHONES"),
        default_country_code=os.getenv("PRISM_DEFAULT_COUNTRY_CODE", "+91").strip(),
        otp_provider=os.getenv("PRISM_OTP_PROVIDER", "console").strip().lower(),
        otp_logging=_bool("PRISM_OTP_LOGGING"),
        otp_ttl_minutes=_int("PRISM_OTP_TTL_MINUTES", 5),
        otp_max_attempts=_int("PRISM_OTP_MAX_ATTEMPTS", 5),
        otp_resend_cooldown_seconds=_int("PRISM_OTP_RESEND_COOLDOWN_SECONDS", 30),
        otp_max_per_hour=_int("PRISM_OTP_MAX_PER_HOUR", 5),
        session_ttl_minutes=_int("PRISM_SESSION_TTL_MINUTES", 60),
        document_storage_root=os.getenv("PRISM_DOCUMENT_STORAGE_ROOT"),
        document_encryption_key=os.getenv("PRISM_DOCUMENT_ENCRYPTION_KEY"),
        document_retention_days=_int("PRISM_DOCUMENT_RETENTION_DAYS", 180),
        account_reference_salt=os.getenv("PRISM_ACCOUNT_REFERENCE_SALT"),
        demo_fixtures=_bool("PRISM_DEMO_FIXTURES"),
        experimental_shadow_scoring=_bool("ENABLE_EXPERIMENTAL_SHADOW_SCORING"),
        phase4_demo=_bool("ENABLE_PHASE4_DEMO"),
        twilio_account_sid=os.getenv("PRISM_TWILIO_ACCOUNT_SID"),
        twilio_auth_token=os.getenv("PRISM_TWILIO_AUTH_TOKEN"),
        twilio_from_number=os.getenv("PRISM_TWILIO_FROM_NUMBER"),
        log_level=os.getenv("PRISM_LOG_LEVEL", "INFO").upper(),
    )


def validate_startup(settings: Settings | None = None) -> Settings:
    """Reject unsafe production configuration; return warnings for other envs."""
    s = settings or load_settings()
    problems: list[str] = []
    if s.env not in VALID_ENVS:
        problems.append(f"PRISM_ENV must be one of {sorted(VALID_ENVS)}")
    if not s.database_url:
        problems.append("PRISM_DATABASE_URL is required")
    if s.otp_provider not in {"console", "twilio"}:
        problems.append("PRISM_OTP_PROVIDER must be 'console' or 'twilio'")
    if s.otp_provider == "twilio" and not (s.twilio_account_sid and s.twilio_auth_token and s.twilio_from_number):
        problems.append("PRISM_OTP_PROVIDER=twilio requires PRISM_TWILIO_ACCOUNT_SID, PRISM_TWILIO_AUTH_TOKEN and PRISM_TWILIO_FROM_NUMBER")
    if s.is_production:
        if s.otp_provider == "console" or s.otp_logging:
            problems.append("Console OTP delivery/logging is forbidden when PRISM_ENV=production")
        if not s.document_encryption_key:
            problems.append("PRISM_DOCUMENT_ENCRYPTION_KEY is required in production")
        if not s.account_reference_salt:
            problems.append("PRISM_ACCOUNT_REFERENCE_SALT is required in production")
        if s.demo_fixtures or s.phase4_demo:
            problems.append("Demo fixtures / Phase 4 demo must be disabled in production")
    if problems:
        raise ConfigurationError("Invalid PRISM configuration: " + "; ".join(problems))
    warnings = []
    if not s.document_encryption_key:
        warnings.append("PRISM_DOCUMENT_ENCRYPTION_KEY not set: uploaded documents are stored unencrypted (development only)")
    if not s.account_reference_salt:
        warnings.append("PRISM_ACCOUNT_REFERENCE_SALT not set: multi-statement account linkage and cross-applicant account matching are unavailable")
    if not s.lender_phones:
        warnings.append("PRISM_LENDER_PHONES is empty: no lender can sign in")
    object.__setattr__(s, "warnings", warnings)
    return s
