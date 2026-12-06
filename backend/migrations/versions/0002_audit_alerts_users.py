"""auditoría, historial de alertas, reconocimientos y estado de usuarios

Revision ID: 0002_audit_alerts_users
Revises: 0001_baseline
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_audit_alerts_users"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("actor_email", sa.String(254), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("entity_type", sa.String(40), nullable=False),
        sa.Column("entity_id", sa.String(64), nullable=True),
        sa.Column("summary", sa.String(300), nullable=False),
    )

    op.create_table(
        "alert_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("site_id", sa.String(36), nullable=False, index=True),
        sa.Column("site_name", sa.String(120), nullable=False),
        sa.Column("transition", sa.String(10), nullable=False),
        sa.Column("alert", sa.String(40), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )

    op.create_table(
        "alert_acknowledgements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("site_id", sa.String(36), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("alert", sa.String(40), nullable=False),
        sa.Column("acknowledged_by", sa.String(254), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("site_id", "alert"),
    )


def downgrade() -> None:
    op.drop_table("alert_acknowledgements")
    op.drop_table("alert_events")
    op.drop_table("audit_events")
    op.drop_column("users", "is_active")
