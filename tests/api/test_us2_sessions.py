import pytest

from tests.api.flows import make_package, register
from tests.conftest import ApiClient, login

pytestmark = pytest.mark.api


@pytest.fixture
def package_id(client: ApiClient, users) -> int:  # type: ignore[no-untyped-def]
    login(client, "duena@example.com")
    pid = make_package(client, [users["tutor"]], hours=4)
    login(client, "ana@example.com")
    return pid


def test_register_returns_total_cut_and_balance(client: ApiClient, package_id: int) -> None:
    r = register(client, package_id)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["total_amount"] == "78000.00"
    assert body["cut"] == {"id": body["cut"]["id"], "cut_date": "2026-05-15",
                           "deferred_to_next": False}
    assert body["package_balance_minutes"] == 120 and body["debt_alert"] is False


def test_materials_cap_exceeded(client: ApiClient, package_id: int) -> None:
    r = register(client, package_id, materials="12000")
    assert r.status_code == 400
    err = r.json()["error"]
    assert err["code"] == "MATERIALS_CAP_EXCEEDED" and "$10.000" in err["message"]


def test_negative_balance_does_not_block(client: ApiClient, package_id: int) -> None:
    register(client, package_id, minutes=180, materials="0")
    r = register(client, package_id, minutes=120, materials="0")
    assert r.status_code == 201
    assert r.json()["package_balance_minutes"] == -60 and r.json()["debt_alert"] is True


def test_stale_version_conflict(client: ApiClient, package_id: int) -> None:
    sid = register(client, package_id).json()["id"]
    r = client.patch(f"/api/v1/sessions/{sid}", json={
        "session_date": "2026-05-10", "duration_minutes": 60, "modality": "VIRTUAL",
        "materials_amount": "0", "version": 99})
    assert r.status_code == 409 and r.json()["error"]["code"] == "STALE_VERSION"
    r = client.patch(f"/api/v1/sessions/{sid}", json={
        "session_date": "2026-05-10", "duration_minutes": 60, "modality": "VIRTUAL",
        "materials_amount": "0", "version": 1})
    assert r.status_code == 200, r.text
    assert r.json()["total_amount"] == "30000.00"


def test_other_tutor_cannot_edit(client: ApiClient, package_id: int) -> None:
    sid = register(client, package_id).json()["id"]
    login(client, "pedro@example.com")
    r = client.patch(f"/api/v1/sessions/{sid}", json={
        "session_date": "2026-05-10", "duration_minutes": 60, "modality": "VIRTUAL",
        "materials_amount": "0", "version": 1})
    assert r.status_code in (403, 404)


def test_delete_restores_balance(client: ApiClient, package_id: int) -> None:
    sid = register(client, package_id).json()["id"]
    assert client.request("DELETE", f"/api/v1/sessions/{sid}").status_code == 204
    login(client, "duena@example.com")
    assert client.get(f"/api/v1/packages/{package_id}").json()["balance_minutes"] == 240


def test_form_options(client: ApiClient, package_id: int) -> None:
    r = client.get("/api/v1/sessions/form-options")
    assert r.status_code == 200
    assert [p["id"] for p in r.json()["packages"]] == [package_id]
    assert "client_rate" not in r.text
