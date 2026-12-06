"""baseline: esquema previo a Alembic (incluye las columnas que antes se añadían a mano)

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _columns(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if "sites" not in _tables():
        op.create_table(
            "sites",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("location", sa.String(200), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("internet_reachable", sa.Boolean(), nullable=True),
            sa.Column("latency_ms", sa.Float(), nullable=True),
            sa.Column("is_silent", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("download_mbps", sa.Float(), nullable=True),
        )
    else:
        missing = {
            "internet_reachable": sa.Column("internet_reachable", sa.Boolean(), nullable=True),
            "latency_ms": sa.Column("latency_ms", sa.Float(), nullable=True),
            "is_silent": sa.Column("is_silent", sa.Boolean(), nullable=False, server_default=sa.false()),
            "download_mbps": sa.Column("download_mbps", sa.Float(), nullable=True),
        }
        for name, column in missing.items():
            if name not in _columns("sites"):
                op.add_column("sites", column)

    if "agents" not in _tables():
        op.create_table(
            "agents",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("site_id", sa.String(36), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("token", sa.String(128), nullable=False, unique=True, index=True),
        )

    if "users" not in _tables():
        op.create_table(
            "users",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("email", sa.String(254), nullable=False, unique=True, index=True),
            sa.Column("password_hash", sa.String(255), nullable=False),
            sa.Column("role", sa.String(20), nullable=False, server_default="viewer"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "notification_channels" not in _tables():
        op.create_table(
            "notification_channels",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("kind", sa.String(20), nullable=False),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("target", sa.String(500), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "health_measurements" not in _tables():
        op.create_table(
            "health_measurements",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("site_id", sa.String(36), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("internet_reachable", sa.Boolean(), nullable=False),
            sa.Column("latency_ms", sa.Float(), nullable=True),
            sa.Column("measured_at", sa.DateTime(timezone=True), nullable=False, index=True),
        )

    if "presence_events" not in _tables():
        op.create_table(
            "presence_events",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("site_id", sa.String(36), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("mac_address", sa.String(17), nullable=False, index=True),
            sa.Column("event_type", sa.String(20), nullable=False),
            sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, index=True),
        )

    if "devices" not in _tables():
        op.create_table(
            "devices",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("site_id", sa.String(36), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("mac_address", sa.String(17), nullable=False),
            sa.Column("ip_address", sa.String(45), nullable=True),
            sa.Column("hostname", sa.String(255), nullable=True),
            sa.Column("manufacturer", sa.String(120), nullable=True),
            sa.Column("device_type", sa.String(30), nullable=False, server_default="unknown"),
            sa.Column("randomized_mac", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("category", sa.String(30), nullable=False, server_default="unknown"),
            sa.Column("is_present", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("site_id", "mac_address"),
        )
    else:
        if "device_type" not in _columns("devices"):
            op.add_column("devices", sa.Column("device_type", sa.String(30), nullable=False, server_default="unknown"))
        if "randomized_mac" not in _columns("devices"):
            op.add_column("devices", sa.Column("randomized_mac", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    raise NotImplementedError("La línea base no se revierte")
