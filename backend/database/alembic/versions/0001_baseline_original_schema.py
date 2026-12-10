"""Baseline: the schema of original PRISM main@4369405.

Equivalent to legacy SQL files 000-004 (backend/database/legacy_sql_migrations),
with key types aligned to the ORM (INTEGER), as the original live database
used (see legacy 005). A database already built from those SQL files can be
adopted with ``alembic stamp 0001`` (see docs/deployment/DATABASE.md).

Revision ID: 0001
Revises:
Create Date: 2026-11-13
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None
S = "prism"


def upgrade():
    op.execute("CREATE SCHEMA IF NOT EXISTS prism")
    op.create_table("users",
        sa.Column("user_id", sa.Integer, primary_key=True),
        sa.Column("full_name", sa.String), sa.Column("email", sa.String),
        sa.Column("phone", sa.String, unique=True), sa.Column("created_at", sa.TIMESTAMP), schema=S)
    op.create_index("ix_prism_users_user_id", "users", ["user_id"], schema=S)
    op.create_table("applications",
        sa.Column("application_id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("prism.users.user_id")),
        sa.Column("application_date", sa.TIMESTAMP), sa.Column("application_status", sa.String), schema=S)
    op.create_index("ix_prism_applications_application_id", "applications", ["application_id"], schema=S)
    op.create_table("consents",
        sa.Column("consent_id", sa.Integer, primary_key=True),
        sa.Column("application_id", sa.Integer, sa.ForeignKey("prism.applications.application_id")),
        sa.Column("bank_consent", sa.Boolean), sa.Column("salary_consent", sa.Boolean),
        sa.Column("utility_consent", sa.Boolean), sa.Column("dpdpa_consent", sa.Boolean),
        sa.Column("consent_version", sa.String), sa.Column("consent_timestamp", sa.TIMESTAMP), schema=S)
    op.create_table("documents",
        sa.Column("document_id", sa.Integer, primary_key=True),
        sa.Column("application_id", sa.Integer, sa.ForeignKey("prism.applications.application_id")),
        sa.Column("document_type", sa.String), sa.Column("file_name", sa.String),
        sa.Column("storage_path", sa.Text), sa.Column("upload_timestamp", sa.TIMESTAMP),
        sa.Column("document_hash", sa.String), sa.Column("parser_version", sa.String),
        sa.Column("processing_status", sa.String), sa.Column("storage_provider", sa.String), schema=S)
    op.create_table("extracted_features",
        sa.Column("feature_id", sa.Integer, primary_key=True),
        sa.Column("application_id", sa.Integer, sa.ForeignKey("prism.applications.application_id")),
        sa.Column("feature_name", sa.String), sa.Column("feature_value", sa.String),
        sa.Column("feature_source", sa.String), sa.Column("created_at", sa.TIMESTAMP), schema=S)
    op.create_table("risk_scores",
        sa.Column("score_id", sa.Integer, primary_key=True),
        sa.Column("application_id", sa.Integer, sa.ForeignKey("prism.applications.application_id")),
        sa.Column("credit_score", sa.Integer), sa.Column("probability_default", sa.Numeric(5, 4)),
        sa.Column("confidence_score", sa.Numeric(5, 2)), sa.Column("risk_tier", sa.String(20)),
        sa.Column("generated_at", sa.TIMESTAMP), sa.Column("model_name", sa.String(50)),
        sa.Column("model_version", sa.String(20)), sa.Column("score_status", sa.String(20)), schema=S)
    op.create_table("shap_explanations",
        sa.Column("explanation_id", sa.Integer, primary_key=True),
        sa.Column("score_id", sa.Integer, sa.ForeignKey("prism.risk_scores.score_id")),
        sa.Column("feature_name", sa.String(100)), sa.Column("shap_value", sa.Numeric(10, 6)),
        sa.Column("score_contribution", sa.Numeric(10, 2)), sa.Column("contribution_type", sa.String(20)),
        sa.Column("feature_rank", sa.Integer), sa.Column("generated_reason", sa.Text),
        sa.Column("created_at", sa.TIMESTAMP), schema=S)
    op.create_table("assessment_details",
        sa.Column("assessment_detail_id", sa.Integer, primary_key=True),
        sa.Column("application_id", sa.Integer, sa.ForeignKey("prism.applications.application_id"), nullable=False),
        sa.Column("score_id", sa.Integer, sa.ForeignKey("prism.risk_scores.score_id"), nullable=False, unique=True),
        sa.Column("fraud_risk", JSONB, nullable=False), sa.Column("document_risk", JSONB, nullable=False),
        sa.Column("created_at", sa.TIMESTAMP, nullable=False), schema=S)
    op.create_index("ix_assessment_details_application_id", "assessment_details", ["application_id"], schema=S)
    op.create_table("audit_events",
        sa.Column("event_id", sa.Integer, primary_key=True),
        sa.Column("application_id", sa.Integer, sa.ForeignKey("prism.applications.application_id"), nullable=False),
        sa.Column("action", sa.String(120), nullable=False), sa.Column("entity", sa.String(80), nullable=False),
        sa.Column("status", sa.String(20), nullable=False), sa.Column("event_timestamp", sa.TIMESTAMP, nullable=False),
        sa.Column("details", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")), schema=S)
    op.execute("CREATE INDEX idx_prism_audit_events_app_time ON prism.audit_events (application_id, event_timestamp DESC)")
    op.create_table("experimental_assessments",
        sa.Column("assessment_id", sa.String(36), primary_key=True),
        sa.Column("application_id", sa.Integer, sa.ForeignKey("prism.applications.application_id"), nullable=False),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("prism.users.user_id"), nullable=False),
        sa.Column("input_sha256", sa.String(64), nullable=False), sa.Column("model_name", sa.String(80), nullable=False),
        sa.Column("model_version", sa.String(64), nullable=False), sa.Column("assessment_status", sa.String(40), nullable=False),
        sa.Column("prediction_cutoff_month", sa.String(7), nullable=False),
        sa.Column("feature_values", JSONB), sa.Column("woe_values", JSONB), sa.Column("feature_contributions", JSONB),
        sa.Column("logit", sa.Numeric(24, 16)), sa.Column("probability_default", sa.Numeric(24, 16)),
        sa.Column("score", sa.Numeric(24, 12)),
        sa.Column("reason_codes", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("recommendations", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("source_document_ids", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("evidence_validation", JSONB, nullable=False),
        sa.Column("document_findings", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("consent_record", JSONB, nullable=False), sa.Column("created_at", sa.TIMESTAMP, nullable=False),
        sa.UniqueConstraint("application_id", "input_sha256", name="uq_experimental_assessment_application_input"),
        schema=S)
    op.create_index("ix_experimental_assessments_app_created", "experimental_assessments", ["application_id", "created_at"], schema=S)
    op.create_index("ix_experimental_assessments_user", "experimental_assessments", ["user_id"], schema=S)
    op.create_table("bank_cashflow_assessments",
        sa.Column("assessment_id", sa.String(36), primary_key=True),
        sa.Column("application_id", sa.Integer, sa.ForeignKey("prism.applications.application_id"), nullable=False),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("prism.users.user_id"), nullable=False),
        sa.Column("input_sha256", sa.String(64), nullable=False), sa.Column("assessment_type", sa.String(40), nullable=False),
        sa.Column("model_version", sa.String(64), nullable=False), sa.Column("assessment_status", sa.String(40), nullable=False),
        sa.Column("evidence_document_ids", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("feature_values", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("score", sa.Integer), sa.Column("probability_default", sa.Numeric(10, 8)),
        sa.Column("feature_contributions", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("reason_codes", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("validation_status", sa.String(32), nullable=False), sa.Column("result_json", JSONB, nullable=False),
        sa.Column("created_at", sa.TIMESTAMP, nullable=False),
        sa.UniqueConstraint("application_id", "input_sha256", name="uq_bank_cashflow_app_input"),
        sa.CheckConstraint("probability_default IS NULL", name="ck_bank_cashflow_no_pd"),
        sa.CheckConstraint("score IS NULL OR (score >= 300 AND score <= 900)", name="ck_bank_cashflow_score_range"),
        schema=S)
    op.create_index("ix_bank_cashflow_app_created", "bank_cashflow_assessments", ["application_id", "created_at"], schema=S)
    op.create_index("ix_bank_cashflow_user", "bank_cashflow_assessments", ["user_id"], schema=S)


def downgrade():
    for table in ("bank_cashflow_assessments", "experimental_assessments", "audit_events", "assessment_details",
                  "shap_explanations", "risk_scores", "extracted_features", "documents", "consents",
                  "applications", "users"):
        op.drop_table(table, schema=S)
