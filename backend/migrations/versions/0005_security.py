"""cifrado en reposo, intentos de acceso persistidos y rotacion de sesiones

Revision ID: 0005_security
Revises: 0004_evidence
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from alembic import op
from cryptography.fernet import InvalidToken

from app.crypto import decrypt, encrypt

revision = "0005_security"
down_revision = "0004_evidence"
branch_labels = None
depends_on = None

ENCRYPTED = (("agents", "id", "token"), ("notification_channels", "id", "target"))


def _is_encrypted(value: str) -> bool:
    try:
        decrypt(value)
    except (InvalidToken, ValueError):
        return False
    return True


def _rewrite(transform, skip) -> None:
    bind = op.get_bind()
    for table, key, column in ENCRYPTED:
        rows = bind.execute(sa.text(f"SELECT {key}, {column} FROM {table}")).all()
        for row_id, value in rows:
            if value is not None and not skip(value):
                bind.execute(sa.text(f"UPDATE {table} SET {column} = :value WHERE {key} = :id"), {"value": transform(value), "id": row_id})


def upgrade() -> None:
    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("agents")}
    with op.batch_alter_table("agents") as batch:
        if "ix_agents_token" in indexes:
            batch.drop_index("ix_agents_token")
        batch.alter_column("token", type_=sa.String(512), existing_nullable=False)
    with op.batch_alter_table("notification_channels") as batch:
        batch.alter_column("target", type_=sa.String(1024), existing_nullable=False)
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "login_failures",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.String(300), nullable=False, index=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )
    _rewrite(encrypt, _is_encrypted)


def downgrade() -> None:
    _rewrite(decrypt, lambda value: not _is_encrypted(value))
    op.drop_table("login_failures")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("password_changed_at")
    with op.batch_alter_table("notification_channels") as batch:
        batch.alter_column("target", type_=sa.String(500), existing_nullable=False)
    with op.batch_alter_table("agents") as batch:
        batch.alter_column("token", type_=sa.String(128), existing_nullable=False)
        batch.create_index("ix_agents_token", ["token"], unique=True)
