"""Add manual_review to reports processing_status constraint

Revision ID: 002
Revises: 001
Create Date: 2026-03-15
"""
from alembic import op

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE reports DROP CONSTRAINT IF EXISTS reports_processing_status_check")
    op.execute(
        "ALTER TABLE reports ADD CONSTRAINT reports_processing_status_check "
        "CHECK (processing_status IN ('processing', 'completed', 'failed', 'manual_review'))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE reports DROP CONSTRAINT IF EXISTS reports_processing_status_check")
    op.execute(
        "ALTER TABLE reports ADD CONSTRAINT reports_processing_status_check "
        "CHECK (processing_status IN ('processing', 'completed', 'failed'))"
    )
