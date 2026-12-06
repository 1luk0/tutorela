"""Las migraciones cubren todas las tablas/columnas del ORM y generan SQL MySQL válido."""

import io
import re
from contextlib import redirect_stdout

from alembic import command
from alembic.config import Config

from app.core.database import Base
from app.core.model_registry import import_all_models


def _offline_sql() -> str:
    cfg = Config("alembic.ini")
    cfg.attributes["database_url"] = "mysql+pymysql://u:p@localhost/tutorela"
    buf = io.StringIO()
    cfg.output_buffer = buf
    with redirect_stdout(io.StringIO()):
        command.upgrade(cfg, "head", sql=True)
    return buf.getvalue()


def test_migrations_create_every_table_and_column() -> None:
    import_all_models()
    sql = _offline_sql()
    for table in Base.metadata.sorted_tables:
        m = re.search(rf"CREATE TABLE {table.name} \((.*?)\n\)", sql, re.S)
        assert m, f"falta CREATE TABLE {table.name}"
        for column in table.columns:
            assert re.search(rf"^\s*`?{column.name}`? ", m.group(1), re.M), (
                f"falta {table.name}.{column.name}")
    assert "ALTER TABLE sessions ADD CONSTRAINT fk_sessions_invoice_id_tutor_invoices" in sql
    assert sql.count("INSERT INTO system_settings") == 12  # 11 iniciales + saldo inicial (0006)
