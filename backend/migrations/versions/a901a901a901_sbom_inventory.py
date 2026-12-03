"""Index legacy Full SBOMs and persist owner rescan requests."""

from itertools import batched

import sqlalchemy as sa
from aag.sbom_impact import inventory_v1
from alembic import op

revision = "a901a901a901"
down_revision = "a701a701a701"
branch_labels = None
depends_on = None


def upgrade():
    def job_column():
        return sa.Column(
            "job_id", sa.String(64), sa.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
        )

    inventories = op.create_table(
        "sbom_inventories", job_column(), sa.Column("complete", sa.Boolean(), nullable=False)
    )
    packages = op.create_table(
        "sbom_packages",
        sa.Column("coordinate_digest", sa.String(64), primary_key=True),
        job_column(),
    )
    op.create_index("ix_sbom_packages_job", "sbom_packages", ["job_id"])
    op.create_table(
        "sbom_rescan_requests",
        job_column(),
        sa.Column("coordinate_digest", sa.String(64), primary_key=True),
        sa.Column("package", sa.String(1024), nullable=False),
        sa.Column("version", sa.String(256), nullable=False),
        sa.Column("requested_by", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
    )
    # Use this revision's columns, independently of future ORM changes. Include reviewed
    # and currently blocked scans so a subsequent approval is immediately searchable.
    jobs = sa.table(
        "jobs",
        sa.column("id"),
        sa.column("status"),
        sa.column("profile"),
        sa.column("result", sa.JSON),
    )
    conn = op.get_bind()
    query = (
        sa.select(jobs.c.id, jobs.c.result)
        .where(jobs.c.status == "COMPLETED", jobs.c.profile == "full")
        .order_by(jobs.c.id)
    )
    after = ""
    while rows := conn.execute(query.where(jobs.c.id > after).limit(25)).all():
        for job_id, result in rows:
            complete, keys = inventory_v1(result)
            conn.execute(inventories.insert().values(job_id=job_id, complete=complete))
            for batch in batched(keys, 500):
                conn.execute(
                    packages.insert(),
                    [{"coordinate_digest": key, "job_id": job_id} for key in batch],
                )
        after = rows[-1].id


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT 1 FROM sbom_rescan_requests)")):
        raise RuntimeError(
            "Retain the read-compatible schema to preserve owner rescan request history."
        )
    op.drop_table("sbom_rescan_requests")
    op.drop_table("sbom_packages")
    op.drop_table("sbom_inventories")
