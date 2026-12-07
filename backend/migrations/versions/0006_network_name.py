"""nombre de la red wifi de la sede

Revision ID: 0006_network_name
Revises: 0005_security
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_network_name"
down_revision = "0005_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("sites") as batch:
        batch.add_column(sa.Column("network_name", sa.String(64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("sites") as batch:
        batch.drop_column("network_name")
