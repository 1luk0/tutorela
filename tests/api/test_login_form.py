"""Inicio de sesión por el formulario HTML de /login (el que usan las personas)."""

import pytest

from tests.conftest import ApiClient

pytestmark = pytest.mark.api


def test_login_form_success_redirects_and_sets_session(client: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    page = client.get("/login")
    assert page.status_code == 200
    r = client.post("/login", data={"email": "duena@example.com", "password": "Clave12345!"})
    assert r.status_code in (302, 303), (r.status_code, r.text[:500])
    assert client.get("/dashboard").status_code == 200


def test_login_form_wrong_password_shows_error(client: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    client.get("/login")
    r = client.post("/login", data={"email": "duena@example.com", "password": "mala-clave-123"})
    assert r.status_code in (200, 400, 401)
    assert "incorrect" in r.text.lower() or "inválid" in r.text.lower()
