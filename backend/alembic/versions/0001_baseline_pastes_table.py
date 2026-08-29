"""Baseline pastes table — idempotent (safe on fresh and legacy databases).

Revision ID: 0001
Revises:
Create Date: 2026-08-29 16:40:00

"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    # Fresh databases get the full table; databases created by the old
    # create_all startup already have it and IF NOT EXISTS is a no-op there.
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS pastes (
            id VARCHAR(36) NOT NULL,
            share_key VARCHAR(8) NOT NULL,
            delete_token VARCHAR(64) NOT NULL DEFAULT '',
            title VARCHAR(255),
            content TEXT NOT NULL,
            language VARCHAR(50),
            expiration VARCHAR(20),
            views INTEGER,
            created_at TIMESTAMPTZ DEFAULT now(),
            updated_at TIMESTAMPTZ DEFAULT now(),
            expires_at TIMESTAMPTZ,
            PRIMARY KEY (id),
            CONSTRAINT uq_pastes_share_key UNIQUE (share_key)
        )
        """
    )

    # Legacy tables (created before delete tokens existed) need the column.
    if bind.dialect.name == "postgresql":
        op.execute(
            "ALTER TABLE pastes ADD COLUMN IF NOT EXISTS "
            "delete_token VARCHAR(64) NOT NULL DEFAULT ''"
        )
    else:
        # SQLite has no IF NOT EXISTS for ADD COLUMN.
        try:
            op.execute(
                "ALTER TABLE pastes ADD COLUMN delete_token VARCHAR(64) NOT NULL DEFAULT ''"
            )
        except Exception as e:
            if "duplicate column" not in str(e).lower():
                raise

    # (Re-)ensure indexes for legacy tables too.
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_pastes_share_key ON pastes (share_key)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_pastes_created_at ON pastes (created_at)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_pastes_expires_at ON pastes (expires_at)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_pastes_language ON pastes (language)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS pastes")
