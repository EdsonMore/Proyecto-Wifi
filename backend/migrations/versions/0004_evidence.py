"""plan contratado, caidas e historial de velocidad

Revision ID: 0004_evidence
Revises: 0003_networks
Create Date: 2026-12-07
"""

from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0004_evidence"
down_revision = "0003_networks"
branch_labels = None
depends_on = None


def _utc(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def upgrade() -> None:
    with op.batch_alter_table("sites") as batch:
        batch.add_column(sa.Column("download_mbps_contratado", sa.Float(), nullable=True))
        batch.add_column(sa.Column("upload_mbps_contratado", sa.Float(), nullable=True))
        batch.add_column(sa.Column("disponibilidad_prometida_pct", sa.Float(), nullable=True))

    outages = op.create_table(
        "outages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("site_id", sa.String(36), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
    )
    op.create_table(
        "speed_tests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("site_id", sa.String(36), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("measured_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("download_mbps", sa.Float(), nullable=True),
        sa.Column("upload_mbps", sa.Float(), nullable=True),
        sa.Column("method", sa.String(80), nullable=False),
    )

    rows = op.get_bind().execute(
        sa.text("SELECT site_id, internet_reachable, measured_at FROM health_measurements ORDER BY site_id, measured_at")
    )
    backfill = []
    open_by_site = {}
    for site_id, reachable, measured_at in rows:
        measured_at = _utc(measured_at)
        started = open_by_site.get(site_id)
        if not reachable and started is None:
            open_by_site[site_id] = measured_at
        elif reachable and started is not None:
            backfill.append({"site_id": site_id, "started_at": started, "ended_at": measured_at, "duration_seconds": int((measured_at - started).total_seconds())})
            del open_by_site[site_id]
    backfill += [{"site_id": site_id, "started_at": started, "ended_at": None, "duration_seconds": None} for site_id, started in open_by_site.items()]
    if backfill:
        op.bulk_insert(outages, backfill)


def downgrade() -> None:
    op.drop_table("speed_tests")
    op.drop_table("outages")
    with op.batch_alter_table("sites") as batch:
        batch.drop_column("disponibilidad_prometida_pct")
        batch.drop_column("upload_mbps_contratado")
        batch.drop_column("download_mbps_contratado")
