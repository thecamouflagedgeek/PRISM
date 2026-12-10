"""OTP providers (TOTP, email, self-hosted SMS), staff accounts and a security event log.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None
S = "prism"


def upgrade():
    # Login factors kept on the user row (borrowers and staff both have one).
    op.add_column("users", sa.Column("totp_secret_encrypted", sa.Text), schema=S)
    op.add_column("users", sa.Column("totp_confirmed_at", sa.TIMESTAMP), schema=S)
    op.add_column("users", sa.Column("totp_last_step", sa.BigInteger), schema=S)

    # A challenge now records how the code is checked and where it was sent.
    op.add_column("auth_otp_challenges",
                  sa.Column("method", sa.String(32), nullable=False, server_default="code"), schema=S)
    op.add_column("auth_otp_challenges", sa.Column("destination", sa.String(254)), schema=S)
    op.add_column("auth_otp_challenges", sa.Column("client_ip", sa.String(64)), schema=S)
    op.alter_column("auth_otp_challenges", "otp_hash", existing_type=sa.String(64), nullable=True, schema=S)
    op.create_index("ix_auth_otp_ip_created", "auth_otp_challenges", ["client_ip", "created_at"], schema=S)

    op.create_table("staff_accounts",
        sa.Column("staff_id", sa.Integer, primary_key=True),
        sa.Column("phone_e164", sa.String(20), nullable=False, unique=True),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("full_name", sa.String(200)),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.TIMESTAMP, nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP, nullable=False),
        sa.CheckConstraint("role IN ('lender', 'admin')", name="ck_staff_accounts_role"),
        schema=S)

    op.create_table("security_events",
        sa.Column("event_id", sa.Integer, primary_key=True),
        sa.Column("event_time", sa.TIMESTAMP, nullable=False),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("actor", sa.String(64)),
        sa.Column("role", sa.String(20)),
        sa.Column("client_ip", sa.String(64)),
        sa.Column("details", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        schema=S)
    op.create_index("ix_security_events_time", "security_events", ["event_time"], schema=S)


def downgrade():
    op.drop_index("ix_security_events_time", table_name="security_events", schema=S)
    op.drop_table("security_events", schema=S)
    op.drop_table("staff_accounts", schema=S)
    op.drop_index("ix_auth_otp_ip_created", table_name="auth_otp_challenges", schema=S)
    op.execute("DELETE FROM prism.auth_otp_challenges WHERE otp_hash IS NULL")
    op.alter_column("auth_otp_challenges", "otp_hash", existing_type=sa.String(64), nullable=False, schema=S)
    op.drop_column("auth_otp_challenges", "client_ip", schema=S)
    op.drop_column("auth_otp_challenges", "destination", schema=S)
    op.drop_column("auth_otp_challenges", "method", schema=S)
    op.drop_column("users", "totp_last_step", schema=S)
    op.drop_column("users", "totp_confirmed_at", schema=S)
    op.drop_column("users", "totp_secret_encrypted", schema=S)
