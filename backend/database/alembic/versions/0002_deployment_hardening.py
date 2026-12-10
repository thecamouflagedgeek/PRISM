"""Deployment hardening: persistent auth, append-only consent, document protection, cross-applicant fingerprints.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-13
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None
S = "prism"


def upgrade():
    op.create_table("auth_otp_challenges",
        sa.Column("challenge_id", sa.Integer, primary_key=True),
        sa.Column("phone_e164", sa.String(20), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("otp_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP, nullable=False),
        sa.Column("expires_at", sa.TIMESTAMP, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("consumed_at", sa.TIMESTAMP), schema=S)
    op.create_index("ix_auth_otp_phone_created", "auth_otp_challenges", ["phone_e164", "created_at"], schema=S)
    op.create_table("auth_sessions",
        sa.Column("token_sha256", sa.String(64), primary_key=True),
        sa.Column("phone_e164", sa.String(64), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("user_id", sa.Integer), sa.Column("application_id", sa.Integer),
        sa.Column("created_at", sa.TIMESTAMP, nullable=False),
        sa.Column("expires_at", sa.TIMESTAMP, nullable=False),
        sa.Column("revoked_at", sa.TIMESTAMP), schema=S)
    op.create_index("ix_auth_sessions_expires", "auth_sessions", ["expires_at"], schema=S)
    op.add_column("consents", sa.Column("withdrawn_at", sa.TIMESTAMP), schema=S)
    op.create_index("ix_consents_application_time", "consents", ["application_id", "consent_timestamp"], schema=S)
    op.add_column("documents", sa.Column("storage_encryption", sa.String(20), nullable=False, server_default="NONE"), schema=S)
    op.add_column("documents", sa.Column("deleted_at", sa.TIMESTAMP), schema=S)
    op.create_table("document_fingerprints",
        sa.Column("fingerprint_id", sa.Integer, primary_key=True),
        sa.Column("document_id", sa.Integer, sa.ForeignKey("prism.documents.document_id"), nullable=False),
        sa.Column("application_id", sa.Integer, sa.ForeignKey("prism.applications.application_id"), nullable=False),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("prism.users.user_id"), nullable=False),
        sa.Column("document_type", sa.String(40), nullable=False),
        sa.Column("document_hash", sa.String(64), nullable=False),
        sa.Column("account_reference_token", sa.String(128)),
        sa.Column("created_at", sa.TIMESTAMP, nullable=False), schema=S)
    op.create_index("ix_doc_fp_hash", "document_fingerprints", ["document_hash"], schema=S)
    op.create_index("ix_doc_fp_account", "document_fingerprints", ["account_reference_token"], schema=S)


def downgrade():
    op.drop_table("document_fingerprints", schema=S)
    op.drop_column("documents", "deleted_at", schema=S)
    op.drop_column("documents", "storage_encryption", schema=S)
    op.drop_index("ix_consents_application_time", table_name="consents", schema=S)
    op.drop_column("consents", "withdrawn_at", schema=S)
    op.drop_table("auth_sessions", schema=S)
    op.drop_table("auth_otp_challenges", schema=S)
