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

TRUE = TRUE_VALUES
VALID_ENVS = {"development", "test", "production"}
# Sign-in code providers. All are open source or standards based; see docs/OTP_OPTIONS.md.
OTP_PROVIDERS = {"totp", "email", "android_sms_gateway", "kannel"}
SMTP_SECURITY = {"starttls", "ssl", "none"}
MIN_SECRET_KEY_LENGTH = 32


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
    secret_key: str | None
    otp_provider: str
    otp_ttl_minutes: int
    otp_max_attempts: int
    otp_resend_cooldown_seconds: int
    otp_max_per_hour: int
    otp_max_per_ip_per_hour: int
    trust_proxy_headers: bool
    totp_issuer: str
    smtp_host: str | None
    smtp_port: int
    smtp_username: str | None
    smtp_password: str | None
    smtp_security: str
    smtp_from: str | None
    smtp_timeout_seconds: int
    sms_gateway_url: str | None
    sms_gateway_username: str | None
    sms_gateway_password: str | None
    kannel_url: str | None
    kannel_username: str | None
    kannel_password: str | None
    kannel_from: str | None
    session_ttl_minutes: int
    document_storage_root: str | None
    document_encryption_key: str | None
    document_retention_days: int
    account_reference_salt: str | None
    experimental_shadow_scoring: bool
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
        secret_key=os.getenv("PRISM_SECRET_KEY") or None,
        otp_provider=os.getenv("PRISM_OTP_PROVIDER", "totp").strip().lower(),
        otp_ttl_minutes=_int("PRISM_OTP_TTL_MINUTES", 5),
        otp_max_attempts=_int("PRISM_OTP_MAX_ATTEMPTS", 5),
        otp_resend_cooldown_seconds=_int("PRISM_OTP_RESEND_COOLDOWN_SECONDS", 30),
        otp_max_per_hour=_int("PRISM_OTP_MAX_PER_HOUR", 5),
        otp_max_per_ip_per_hour=_int("PRISM_OTP_MAX_PER_IP_PER_HOUR", 30),
        trust_proxy_headers=_bool("PRISM_TRUST_PROXY_HEADERS"),
        totp_issuer=os.getenv("PRISM_TOTP_ISSUER", "PRISM").strip() or "PRISM",
        smtp_host=os.getenv("PRISM_SMTP_HOST") or None,
        smtp_port=_int("PRISM_SMTP_PORT", 587),
        smtp_username=os.getenv("PRISM_SMTP_USERNAME") or None,
        smtp_password=os.getenv("PRISM_SMTP_PASSWORD") or None,
        smtp_security=os.getenv("PRISM_SMTP_SECURITY", "starttls").strip().lower(),
        smtp_from=os.getenv("PRISM_SMTP_FROM") or None,
        smtp_timeout_seconds=_int("PRISM_SMTP_TIMEOUT_SECONDS", 15),
        sms_gateway_url=os.getenv("PRISM_SMS_GATEWAY_URL") or None,
        sms_gateway_username=os.getenv("PRISM_SMS_GATEWAY_USERNAME") or None,
        sms_gateway_password=os.getenv("PRISM_SMS_GATEWAY_PASSWORD") or None,
        kannel_url=os.getenv("PRISM_KANNEL_URL") or None,
        kannel_username=os.getenv("PRISM_KANNEL_USERNAME") or None,
        kannel_password=os.getenv("PRISM_KANNEL_PASSWORD") or None,
        kannel_from=os.getenv("PRISM_KANNEL_FROM") or None,
        session_ttl_minutes=_int("PRISM_SESSION_TTL_MINUTES", 60),
        document_storage_root=os.getenv("PRISM_DOCUMENT_STORAGE_ROOT"),
        document_encryption_key=os.getenv("PRISM_DOCUMENT_ENCRYPTION_KEY"),
        document_retention_days=_int("PRISM_DOCUMENT_RETENTION_DAYS", 180),
        account_reference_salt=os.getenv("PRISM_ACCOUNT_REFERENCE_SALT"),
        experimental_shadow_scoring=_bool("ENABLE_EXPERIMENTAL_SHADOW_SCORING"),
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
    if not s.secret_key or len(s.secret_key) < MIN_SECRET_KEY_LENGTH:
        problems.append(f"PRISM_SECRET_KEY is required (at least {MIN_SECRET_KEY_LENGTH} characters; "
                        "generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\")")
    problems.extend(otp_provider_problems(s))
    if s.is_production:
        if not s.document_encryption_key:
            problems.append("PRISM_DOCUMENT_ENCRYPTION_KEY is required in production")
        if not s.account_reference_salt:
            problems.append("PRISM_ACCOUNT_REFERENCE_SALT is required in production")
        if not s.cors_origins or "*" in s.cors_origins:
            problems.append("PRISM_CORS_ORIGINS must list the exact web origin(s) in production (no '*')")
    if problems:
        raise ConfigurationError("Invalid PRISM configuration: " + "; ".join(problems))
    warnings = []
    if not s.document_encryption_key:
        warnings.append("PRISM_DOCUMENT_ENCRYPTION_KEY not set: uploaded documents are stored unencrypted (development only)")
    if not s.account_reference_salt:
        warnings.append("PRISM_ACCOUNT_REFERENCE_SALT not set: multi-statement account linkage and cross-applicant account matching are unavailable")
    if not s.lender_phones:
        warnings.append("PRISM_LENDER_PHONES is empty: only staff accounts created with "
                        "'python -m scripts.manage_users' can sign in as lenders")
    object.__setattr__(s, "warnings", warnings)
    return s


def otp_provider_problems(s: Settings) -> list[str]:
    """Configuration errors for the selected sign-in code provider (empty when complete)."""
    if s.otp_provider not in OTP_PROVIDERS:
        return [f"PRISM_OTP_PROVIDER must be one of {sorted(OTP_PROVIDERS)}"]
    if s.otp_provider == "email":
        missing = [name for name, value in (("PRISM_SMTP_HOST", s.smtp_host), ("PRISM_SMTP_FROM", s.smtp_from))
                   if not value]
        problems = [f"PRISM_OTP_PROVIDER=email requires {', '.join(missing)}"] if missing else []
        if s.smtp_security not in SMTP_SECURITY:
            problems.append(f"PRISM_SMTP_SECURITY must be one of {sorted(SMTP_SECURITY)}")
        if s.smtp_security == "none" and s.smtp_password:
            problems.append("PRISM_SMTP_SECURITY=none would send the SMTP password unencrypted; use starttls or ssl")
        return problems
    if s.otp_provider == "android_sms_gateway":
        if not (s.sms_gateway_url and s.sms_gateway_username and s.sms_gateway_password):
            return ["PRISM_OTP_PROVIDER=android_sms_gateway requires PRISM_SMS_GATEWAY_URL, "
                    "PRISM_SMS_GATEWAY_USERNAME and PRISM_SMS_GATEWAY_PASSWORD"]
    if s.otp_provider == "kannel":
        if not (s.kannel_url and s.kannel_username and s.kannel_password):
            return ["PRISM_OTP_PROVIDER=kannel requires PRISM_KANNEL_URL, PRISM_KANNEL_USERNAME and PRISM_KANNEL_PASSWORD"]
    return []
