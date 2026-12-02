"""Persist finding exception requests and the exact rules applied at scan completion."""

import sqlalchemy as sa
from alembic import op

revision = "a701a701a701"
down_revision = "a601a601a601"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "exception_requests",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("owner_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("origin_job_id", sa.String(64), sa.ForeignKey("jobs.id"), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("evidence_digest", sa.String(64), nullable=False),
        sa.Column("occurrence", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.Float(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("decided_by", sa.String(64), sa.ForeignKey("users.id")),
        sa.Column("decision_reason", sa.Text()),
        sa.Column("decided_at", sa.Float()),
        sa.Column("exception_id", sa.String(64), sa.ForeignKey("exceptions.id"), unique=True),
    )
    op.create_index(
        "ix_exception_requests_origin_created",
        "exception_requests",
        ["origin_job_id", "created_at", "id"],
    )
    op.create_index("ix_exception_requests_created", "exception_requests", ["created_at", "id"])
    pending = sa.text("status = 'pending'")
    op.create_index(
        "uq_exception_requests_pending",
        "exception_requests",
        ["origin_job_id", "fingerprint", "occurrence"],
        unique=True,
        sqlite_where=pending,
        postgresql_where=pending,
    )
    op.create_table(
        "scan_exception_applications",
        sa.Column("job_id", sa.String(64), sa.ForeignKey("jobs.id"), primary_key=True),
        sa.Column("exception_id", sa.String(64), sa.ForeignKey("exceptions.id"), primary_key=True),
    )
    op.create_index(
        "ix_scan_exception_applications_exception_id",
        "scan_exception_applications",
        ["exception_id"],
    )


def downgrade():
    bind = op.get_bind()
    if bind.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM exception_requests)")) or bind.scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM scan_exception_applications)")
    ):
        raise RuntimeError(
            "Retain the read-compatible schema to preserve exception decision and application history."
        )
    op.drop_table("scan_exception_applications")
    op.drop_table("exception_requests")
