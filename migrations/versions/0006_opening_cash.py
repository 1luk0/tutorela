"""Parámetro OPENING_CASH (saldo inicial de caja) para el estado actual de la empresa.

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Solo si no existe (idempotente). Valor 0: la Dueña lo ajusta en /configuracion.
    op.execute(
        "INSERT INTO system_settings (setting_key, value, valid_from, reason, created_at, "
        "updated_at) SELECT 'OPENING_CASH', '\"0.00\"', '2026-01-01 00:00:00', "
        "'Valor inicial; registre el saldo real del banco en /configuracion', "
        "'2026-01-01 00:00:00', '2026-01-01 00:00:00' FROM DUAL WHERE NOT EXISTS "
        "(SELECT 1 FROM system_settings WHERE setting_key = 'OPENING_CASH')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM system_settings WHERE setting_key = 'OPENING_CASH'")
