"""Alembic environment: migrations are explicit, versioned scripts (no autogenerate at runtime)."""
import os
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

if os.getenv("PRISM_SKIP_DOTENV", "").lower() not in {"1", "true", "yes", "on"}:
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
url = config.attributes.get("database_url") or os.getenv("PRISM_DATABASE_URL")
if not url:
    raise RuntimeError("PRISM_DATABASE_URL is not set; cannot run migrations")


def run_migrations_offline():
    context.configure(url=url, literal_binds=True, version_table_schema="prism")
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    engine = create_engine(url)
    with engine.connect() as connection:
        connection.execute(text("CREATE SCHEMA IF NOT EXISTS prism"))
        connection.commit()
        context.configure(connection=connection, version_table_schema="prism",
                          transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
