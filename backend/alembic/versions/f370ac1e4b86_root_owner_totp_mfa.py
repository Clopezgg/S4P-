"""Add encrypted TOTP second factor for ROOT OWNER."""

import sqlalchemy as sa

from alembic import op

revision = "f370ac1e4b86"
down_revision = "e26f9b0d3a75"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("root_totp_secret_encrypted", sa.String(500)))
    op.add_column(
        "users", sa.Column("root_totp_enabled", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("users", sa.Column("root_totp_last_counter", sa.Integer()))


def downgrade() -> None:
    op.drop_column("users", "root_totp_last_counter")
    op.drop_column("users", "root_totp_enabled")
    op.drop_column("users", "root_totp_secret_encrypted")
