import pytest

from tests.api.flows import approved_invoice, make_package, register
from tests.conftest import ApiClient, login

pytestmark = pytest.mark.api


def test_tutor_forbidden_on_audit_and_checks(client: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    login(client, "duena@example.com")
    pid = make_package(client, [users["tutor"]])
    login(client, "ana@example.com")
    body = register(client, pid).json()
    assert client.get(f"/api/v1/cuts/{body['cut']['id']}/audit").status_code == 403
    assert client.put(f"/api/v1/sessions/{body['id']}/checks",
                      json={"planning_verified": True, "feedback_verified": True}
                      ).status_code == 403


def test_owner_can_audit_and_approval_response(client: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    login(client, "duena@example.com")
    pid = make_package(client, [users["tutor"]], hours=10)
    login(client, "ana@example.com")
    a = register(client, pid).json()
    b = register(client, pid, minutes=60, materials="0").json()
    login(client, "duena@example.com")
    client.put(f"/api/v1/sessions/{a['id']}/checks",
               json={"planning_verified": True, "feedback_verified": True})
    client.put(f"/api/v1/sessions/{b['id']}/checks",
               json={"planning_verified": True, "feedback_verified": False})
    audit = client.get(f"/api/v1/cuts/{a['cut']['id']}/audit").json()
    assert audit["tutors"][0]["ready"] == 1 and audit["tutors"][0]["incomplete"] == 1
    r = client.post(f"/api/v1/cuts/{a['cut']['id']}/tutors/{users['tutor']}/approve")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["approved_sessions"] == 1 and body["deferred_sessions"] == 1
    assert body["invoice"]["number"] == "CC-2026-000001"
    again = client.post(f"/api/v1/cuts/{a['cut']['id']}/tutors/{users['tutor']}/approve")
    assert again.status_code == 409


def test_approval_after_deadline(client: ApiClient, users, clock) -> None:  # type: ignore[no-untyped-def]
    from datetime import date, datetime
    login(client, "duena@example.com")
    pid = make_package(client, [users["tutor"]])
    login(client, "ana@example.com")
    body = register(client, pid).json()
    clock.set(datetime(2026, 5, 16, 6), date(2026, 5, 16))
    login(client, "luis@example.com")
    r = client.post(f"/api/v1/cuts/{body['cut']['id']}/tutors/{users['tutor']}/approve")
    assert r.status_code == 400 and r.json()["error"]["code"] == "APPROVAL_DEADLINE_PASSED"


def test_full_cycle_helper(client: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    data = approved_invoice(client, users)
    assert data["invoice"]["total"] == "78000.00"
