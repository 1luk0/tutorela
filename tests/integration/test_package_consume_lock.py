"""T064: consumos simultáneos sobre un paquete (SELECT … FOR UPDATE) dan el saldo exacto."""

import threading
from typing import Any

import pytest

from app.core.container import Container
from tests.api.flows import make_package
from tests.conftest import ApiClient, login

pytestmark = pytest.mark.integration
WORKERS = 8


def test_concurrent_consume_is_exact(mysql_engine: Any, client: ApiClient, users: Any,
                                     services: Any) -> None:
    login(client, "duena@example.com")
    package_id = make_package(client, [users["tutor"]], hours=4)
    barrier = threading.Barrier(WORKERS)
    errors: list[BaseException] = []

    def worker() -> None:
        session = services.db.new_session()
        try:
            barrier.wait()
            Container(services, session).packages.consume(package_id, 60)
            session.commit()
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
    body = client.get(f"/api/v1/packages/{package_id}").json()
    assert body["balance_minutes"] == 240 - 60 * WORKERS
    assert body["debt_alert_active"] is True
