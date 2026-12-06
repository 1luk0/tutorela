import pytest

from tests.api.flows import make_client_with_student, make_package
from tests.conftest import ApiClient, login

pytestmark = pytest.mark.api


def test_package_value_and_alerts(as_owner: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    client_id, student_id = make_client_with_student(as_owner)
    r = as_owner.post("/api/v1/packages", json={
        "client_id": client_id, "package_type": "INDIVIDUAL", "hours": 7.5,
        "student_ids": [student_id], "tutor_ids": [users["tutor"]]})
    assert r.status_code == 201, r.text
    assert r.json()["total_value"] == "450000.00"
    assert as_owner.get("/api/v1/packages/alerts").json() == []


def test_settle_and_mark_paid(client: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    login(client, "duena@example.com")
    pid = make_package(client, [users["tutor"]], hours=1)
    login(client, "ana@example.com")
    from tests.api.flows import register
    assert register(client, pid, minutes=120, materials="0").status_code == 201
    login(client, "luis@example.com")
    assert [p["id"] for p in client.get("/api/v1/packages/alerts").json()] == [pid]
    assert client.post(f"/api/v1/packages/{pid}/settle-debt",
                       json={"method": "EXTRA_CHARGE"}).status_code == 403
    login(client, "duena@example.com")
    r = client.post(f"/api/v1/packages/{pid}/settle-debt", json={"method": "EXTRA_CHARGE"})
    assert r.status_code == 201, r.text
    assert r.json()["amount"] == "40000.00"
    r = client.post(f"/api/v1/debt-settlements/{r.json()['id']}/mark-paid",
                    json={"paid_on": "2026-05-10"})
    assert r.status_code == 200 and r.json()["payment_status"] == "PAID"
    r = client.post(f"/api/v1/packages/{pid}/mark-paid", json={"paid_on": "2026-05-09"})
    assert r.status_code == 200 and r.json()["payment_status"] == "PAID"


def test_tutor_sees_minimal_package(client: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    login(client, "duena@example.com")
    pid = make_package(client, [users["tutor"]])
    login(client, "ana@example.com")
    r = client.get(f"/api/v1/packages/{pid}")
    assert r.status_code == 200
    assert "total_value" not in r.json() and "guardian" not in r.text
    login(client, "pedro@example.com")
    assert client.get(f"/api/v1/packages/{pid}").status_code == 400
