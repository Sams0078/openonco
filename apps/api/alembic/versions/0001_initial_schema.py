"""initial schema: model_registry, analysis_runs, cbc_records, imaging_records, audit_events

Revision ID: 0001
Revises:
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENGINE_CHECK = "engine IN ('hematology', 'vision', 'multimodal')"


def _created_at() -> sa.Column[sa.DateTime]:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "model_registry",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.String(length=160), nullable=False),
        sa.Column("model_key", sa.String(length=128), nullable=False),
        sa.Column("engine", sa.String(length=32), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=False),
        sa.Column("manifest_file", sa.String(length=512), nullable=False),
        sa.Column(
            "registered_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_model_registry"),
        sa.UniqueConstraint("model_key", "version", name="uq_model_registry_model_key_version"),
        sa.UniqueConstraint("model_id", name="uq_model_registry_model_id"),
        sa.CheckConstraint(ENGINE_CHECK, name="ck_model_registry_engine"),
    )

    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("engine", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("subject_ref", sa.String(length=128), nullable=True),
        sa.Column("model_registry_id", sa.Uuid(), nullable=True),
        sa.Column("research_only", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_analysis_runs"),
        sa.ForeignKeyConstraint(
            ["model_registry_id"],
            ["model_registry.id"],
            name="fk_analysis_runs_model_registry_id_model_registry",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(ENGINE_CHECK, name="ck_analysis_runs_engine"),
        sa.CheckConstraint("research_only = true", name="ck_analysis_runs_research_only"),
    )
    op.create_index(
        "ix_analysis_runs_engine_created_at",
        "analysis_runs",
        ["engine", sa.text("created_at DESC")],
    )

    op.create_table(
        "cbc_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("age_bucket", sa.String(length=16), nullable=True),
        sa.Column("sex", sa.String(length=16), nullable=True),
        sa.Column("analytes", sa.JSON(), nullable=False),
        sa.Column("derived", sa.JSON(), nullable=True),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_cbc_records"),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analysis_runs.id"],
            name="fk_cbc_records_run_id_analysis_runs",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("run_id", name="uq_cbc_records_run_id"),
    )

    op.create_table(
        "imaging_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("image_sha256", sa.String(length=64), nullable=False),
        sa.Column("image_format", sa.String(length=16), nullable=False),
        sa.Column("width_px", sa.Integer(), nullable=False),
        sa.Column("height_px", sa.Integer(), nullable=False),
        sa.Column("iqa", sa.JSON(), nullable=True),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_imaging_records"),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analysis_runs.id"],
            name="fk_imaging_records_run_id_analysis_runs",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("run_id", name="uq_imaging_records_run_id"),
    )

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=128), nullable=True),
        sa.Column("entity_type", sa.String(length=64), nullable=True),
        sa.Column("entity_id", sa.String(length=128), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_audit_events"),
    )
    op.create_index(
        "ix_audit_events_event_type_created_at", "audit_events", ["event_type", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_audit_events_event_type_created_at", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_table("imaging_records")
    op.drop_table("cbc_records")
    op.drop_index("ix_analysis_runs_engine_created_at", table_name="analysis_runs")
    op.drop_table("analysis_runs")
    op.drop_table("model_registry")
