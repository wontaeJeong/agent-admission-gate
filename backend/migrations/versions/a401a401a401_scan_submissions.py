"""Persist owner-scoped scan submission receipts."""

import sqlalchemy as sa
from alembic import op

revision = "a401a401a401"
down_revision = "d2d2d2d2d202"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "scan_submissions",
        sa.Column("owner_id", sa.String(64), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("key_digest", sa.String(64), primary_key=True),
        sa.Column("request_digest", sa.String(64), nullable=False),
        sa.Column(
            "job_id",
            sa.String(64),
            sa.ForeignKey("jobs.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
            nullable=False,
        ),
    )


def downgrade():
    op.drop_table("scan_submissions")
