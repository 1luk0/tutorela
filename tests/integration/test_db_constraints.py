"""T125: los CHECK y UNIQUE de data-model.md rechazan datos inválidos escritos directamente.

Corre contra MySQL si TEST_DATABASE_URL está definida; si no, contra SQLite (mismos CHECK).
"""

from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.api.flows import approved_invoice, make_package, register
from tests.conftest import ApiClient, login

pytestmark = pytest.mark.integration


@pytest.fixture
def ids(client: ApiClient, users: dict[str, int]) -> dict[str, Any]:
    data = approved_invoice(client, users)
    login(client, "ana@example.com")
    r = client.post(f"/api/v1/invoices/{data['invoice']['id']}/signed",
                    files={"file": ("c.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert r.status_code == 200, r.text
    data["signed_id"] = r.json()["files"][0]["id"]
    login(client, "duena@example.com")
    pid = make_package(client, [users["tutor"]], hours=1)
    login(client, "ana@example.com")
    assert register(client, pid, materials="0").status_code == 201
    login(client, "duena@example.com")
    r = client.post(f"/api/v1/packages/{pid}/settle-debt", json={"method": "EXTRA_CHARGE"})
    assert r.status_code == 201, r.text
    data["settlement_id"] = r.json()["id"]
    return data


def _rejects(db: Any, sql: str, **params: Any) -> None:
    with db.engine.connect() as conn:
        trans = conn.begin()
        try:
            with pytest.raises(DBAPIError) as exc:
                conn.execute(text(sql), params)
            msg = str(exc.value.orig).lower()
            assert any(k in msg for k in VIOLATION_MARKERS), msg
        finally:
            trans.rollback()


VIOLATION_MARKERS = ("check constraint", "unique constraint", "duplicate entry",
                     "is violated", "not null constraint")

CASES = [
    ("UPDATE sessions SET duration_minutes = 20 WHERE id = :session_id", "duración múltiplo de 15"),
    ("UPDATE sessions SET duration_minutes = 495 WHERE id = :session_id", "duración máxima"),
    ("UPDATE sessions SET materials_amount = -1 WHERE id = :session_id", "materiales >= 0"),
    ("UPDATE sessions SET materials_amount = 999999 WHERE id = :session_id", "tope de materiales"),
    ("UPDATE sessions SET invoice_id = NULL WHERE id = :session_id", "APROBADA exige cuenta"),
    ("UPDATE students SET is_minor_at_registration = 1, guardian_id = NULL", "menor sin acudiente"),
    ("UPDATE hour_packages SET purchased_minutes = 20 WHERE id = :package_id",
     "minutos de paquete"),
    ("UPDATE hour_packages SET payment_status = 'PAID', paid_on = NULL WHERE id = :package_id",
     "pagado exige fecha"),
    ("UPDATE package_debt_settlements SET minutes = 0 WHERE id = :settlement_id", "minutos > 0"),
    ("UPDATE package_debt_settlements SET amount = NULL WHERE id = :settlement_id",
     "campos por método"),
    ("UPDATE tutor_invoices SET total = total + 1 WHERE id = :invoice_id", "total = suma"),
    ("UPDATE tutor_invoices SET status = 'PAGADA', disbursement_date = NULL WHERE id = :invoice_id",
     "pagada exige fecha"),
    ("UPDATE invoice_signed_files SET review_status = 'REJECTED', rejection_reason = NULL "
     "WHERE id = :signed_id", "rechazo exige motivo"),
    ("UPDATE pay_cuts SET period_end = '2000-01-01' WHERE id = :cut_id", "rango del corte"),
    ("UPDATE users SET email = 'duena@example.com' WHERE email = 'ana@example.com'",
     "correo único"),
    ("DUPLICATE_INVOICE", "una cuenta por corte y tutor"),
]


def _duplicate_invoice_sql(dialect: str) -> str:
    """Copia la cuenta con otro número: viola unique (cut_id, tutor_id)."""
    from app.core.database import Base
    from app.core.model_registry import import_all_models

    import_all_models()
    cols = [c.name for c in Base.metadata.tables["tutor_invoices"].columns if c.name != "id"]
    new_number = "CONCAT(number, '-x')" if dialect == "mysql" else "number || '-x'"
    select = ", ".join(new_number if c == "number" else c for c in cols)
    return (f"INSERT INTO tutor_invoices ({', '.join(cols)}) "
            f"SELECT {select} FROM tutor_invoices WHERE id = :invoice_id")


@pytest.mark.parametrize(("sql", "rule"), CASES, ids=[c[1] for c in CASES])
def test_constraint_rejects(db: Any, ids: dict[str, Any], sql: str, rule: str) -> None:
    params = {"session_id": ids["session_id"], "package_id": ids["package_id"],
              "invoice_id": ids["invoice"]["id"], "signed_id": ids["signed_id"],
              "settlement_id": ids["settlement_id"], "cut_id": ids["cut_id"]}
    if sql == "DUPLICATE_INVOICE":
        sql = _duplicate_invoice_sql(db.engine.dialect.name)
    used = {k: v for k, v in params.items() if f":{k}" in sql}
    _rejects(db, sql, **used)
