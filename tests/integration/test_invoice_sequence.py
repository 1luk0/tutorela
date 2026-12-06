"""T097: generaciones concurrentes obtienen consecutivos distintos (sequences FOR UPDATE)."""

import threading
from typing import Any

import pytest
from sqlalchemy import text

from app.modules.billing_cuts.repositories import SqlSequenceRepository

pytestmark = pytest.mark.integration
WORKERS = 10


def test_concurrent_numbers_are_unique(mysql_engine: Any, services: Any) -> None:
    barrier = threading.Barrier(WORKERS)
    values: list[int] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def worker() -> None:
        session = services.db.new_session()
        try:
            barrier.wait()  # también ejercita la creación concurrente de la fila
            value = SqlSequenceRepository(session).next_value("invoice-2026")
            session.commit()
            with lock:
                values.append(value)
        except BaseException as e:  # noqa: BLE001
            errors.append(e)
            session.rollback()
        finally:
            session.close()

    threads = [threading.Thread(target=worker) for _ in range(WORKERS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert sorted(values) == list(range(1, WORKERS + 1))
    with services.db.engine.connect() as conn:
        assert conn.execute(text("SELECT next_value FROM sequences WHERE name = 'invoice-2026'")
                            ).scalar() == WORKERS + 1


def test_invoice_number_unique_in_db(mysql_engine: Any) -> None:
    with mysql_engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT COUNT(*) FROM information_schema.statistics WHERE table_schema = DATABASE() "
            "AND table_name = 'tutor_invoices' AND index_name = 'uq_tutor_invoices_number' "
            "AND non_unique = 0")).scalar()
    assert rows == 1
