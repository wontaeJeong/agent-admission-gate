"""Link newly issued device keys to their registered client."""

from alembic import op

revision = "a601a601a601"
down_revision = "a401a401a401"
branch_labels = None
depends_on = None


def upgrade():
    # Inline REFERENCES works without a table rebuild on SQLite and PostgreSQL.
    op.execute(
        "ALTER TABLE api_keys ADD COLUMN client_id VARCHAR(64) REFERENCES device_clients(id)"
    )
    op.create_index("ix_api_keys_client_id", "api_keys", ["client_id"])


def downgrade():
    op.drop_index("ix_api_keys_client_id", table_name="api_keys")
    op.drop_column("api_keys", "client_id")
