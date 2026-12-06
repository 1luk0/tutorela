import pytest

from tests.api.flows import make_client_with_student
from tests.conftest import ApiClient, create_user, login

pytestmark = pytest.mark.api


def test_no_self_registration_route(client: ApiClient) -> None:
    for path in ("/register", "/registro", "/signup", "/api/v1/auth/register"):
        assert client.post(path, json={}).status_code in (404, 405)


def test_owner_creates_tutor_with_temporary_password(as_owner: ApiClient) -> None:
    r = as_owner.post("/api/v1/users", json={
        "role": "TUTOR", "full_name": "Nueva Tutora", "document_number": "52.123.456",
        "email": "nueva@example.com", "phone": "300 123 4567"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["user"]["document_number"] == "52123456"
    assert len(body["temporary_password"]) >= 10


def test_cannot_create_owner(as_owner: ApiClient) -> None:
    r = as_owner.post("/api/v1/users", json={
        "role": "OWNER", "full_name": "Otra Dueña", "document_number": "1234567",
        "email": "x@example.com", "phone": "3001234567"})
    assert r.status_code == 422


def test_accountant_forbidden_to_create_users(as_accountant: ApiClient) -> None:
    r = as_accountant.post("/api/v1/users", json={
        "role": "TUTOR", "full_name": "X Y", "document_number": "1234567",
        "email": "x@example.com", "phone": "3001234567"})
    assert r.status_code == 403
    # El Auxiliar solo lista tutores
    roles = {u["role"] for u in as_accountant.get("/api/v1/users").json()}
    assert roles == {"TUTOR"}


def test_tutor_forbidden_on_clients_and_dashboard(as_tutor: ApiClient) -> None:
    assert as_tutor.get("/api/v1/clients").status_code == 403
    assert as_tutor.get("/api/v1/dashboard/summary").status_code == 403
    assert as_tutor.get("/dashboard").status_code == 403


def test_inactive_user_cannot_login(client: ApiClient, services, users) -> None:  # type: ignore[no-untyped-def]
    create_user(services, __import__("app.core.security.rbac", fromlist=["Role"]).Role.TUTOR,
                "inactivo@example.com", active=False)
    client.get("/login")
    r = client.post("/api/v1/auth/login",
                    json={"email": "inactivo@example.com", "password": "Clave12345!"})
    assert r.status_code == 401


def test_deactivation_revokes_session(client: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    login(client, "ana@example.com")
    tutor_cookies = dict(client.cookies)
    login(client, "duena@example.com")
    assert client.post(f"/api/v1/users/{users['tutor']}/deactivate").status_code == 200
    client.cookies.clear()
    for k, v in tutor_cookies.items():
        client.cookies.set(k, v)
    assert client.get("/api/v1/auth/me").status_code == 401


def test_write_without_csrf_rejected(as_owner: ApiClient) -> None:
    from fastapi.testclient import TestClient
    r = TestClient.request(as_owner, "POST", "/api/v1/clients",
                           json={"full_name": "Sin CSRF", "phone": "3001234567"})
    assert r.status_code == 403


def test_minor_without_guardian_rejected(as_owner: ApiClient) -> None:
    client_id, _ = make_client_with_student(as_owner)
    r = as_owner.post(f"/api/v1/clients/{client_id}/students", json={
        "full_name": "Tomás Pérez", "birth_date": "2014-03-01", "consent_date": "2026-05-01"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "MINOR_REQUIRES_GUARDIAN"
    g = as_owner.post(f"/api/v1/clients/{client_id}/guardians", json={
        "full_name": "María Pérez", "document_type": "CC", "document_number": "52123456",
        "relationship": "Madre", "phone": "3009876543", "email": "maria@example.com"})
    assert g.status_code == 201, g.text
    r = as_owner.post(f"/api/v1/clients/{client_id}/students", json={
        "full_name": "Tomás Pérez", "birth_date": "2014-03-01", "consent_date": "2026-05-01",
        "guardian_id": g.json()["id"]})
    assert r.status_code == 201
    assert r.json()["is_minor_at_registration"] is True


def test_consent_support_upload_and_download(as_owner: ApiClient) -> None:
    _, student_id = make_client_with_student(as_owner)
    r = as_owner.put(f"/api/v1/students/{student_id}/consent-support",
                     files={"file": ("aut.pdf", b"%PDF-1.4 autorizacion", "application/pdf")})
    assert r.status_code == 200, r.text
    r = as_owner.get(f"/api/v1/students/{student_id}/consent-support")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
