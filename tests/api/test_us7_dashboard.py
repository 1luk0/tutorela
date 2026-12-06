import pytest

from tests.api.flows import approved_invoice
from tests.conftest import ApiClient, login

pytestmark = pytest.mark.api


def test_dashboard_permissions_and_structure(client: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    approved_invoice(client, users)
    login(client, "luis@example.com")
    assert client.get("/api/v1/dashboard/summary").status_code == 403
    login(client, "ana@example.com")
    assert client.get("/api/v1/dashboard/summary").status_code == 403
    login(client, "duena@example.com")
    r = client.get("/api/v1/dashboard/summary?month=2026-05")
    assert r.status_code == 200, r.text
    body = r.json()
    for key in ("income_paid", "income_pending", "expenses_paid", "expenses_pending", "alerts",
                "total_minutes", "hours_by_tutor", "period"):
        assert key in body
    assert body["expenses_pending"] == "78000.00"
    assert body["total_minutes"] == 120
    r = client.get("/api/v1/dashboard/summary?from=2026-05-01&to=2026-05-15")
    assert r.status_code == 200
