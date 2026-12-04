"""Keep CI-verified and declared source evidence attached to the individual ZIP receipt."""

import sqlalchemy as sa
from alembic import op

revision = "aa10aa10aa10"
down_revision = "a901a901a901"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("jobs", sa.Column("zip_provenance", sa.JSON(), nullable=True))


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS(SELECT 1 FROM jobs WHERE zip_provenance IS NOT NULL)")
    ):
        raise RuntimeError("Retain the read-compatible schema to preserve ZIP provenance receipts.")
    op.drop_column("jobs", "zip_provenance")
