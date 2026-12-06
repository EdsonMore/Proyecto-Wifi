"""redes detectadas por huella del gateway

Revision ID: 0003_networks
Revises: 0002_audit_alerts_users
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_networks"
down_revision = "0002_audit_alerts_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "networks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("fingerprint", sa.String(17), nullable=False, unique=True, index=True),
        sa.Column("site_id", sa.String(36), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("gateway_ip", sa.String(45), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("networks")
