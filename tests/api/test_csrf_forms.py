"""CSRF en formularios HTML: el token viaja en el campo `csrf_token` del cuerpo urlencoded."""

import pytest
from fastapi.testclient import TestClient

from app.core.security.csrf import CSRF_COOKIE
from tests.conftest import ApiClient

pytestmark = pytest.mark.api
FORM = {"full_name": "Familia Formulario", "phone": "3001234567"}


def _raw_post(c: ApiClient, url: str, data: dict[str, str]):  # type: ignore[no-untyped-def]
    return TestClient.request(c, "POST", url, data=data)


def test_form_post_with_body_token_is_accepted(as_owner: ApiClient) -> None:
    token = as_owner.cookies.get(CSRF_COOKIE)
    r = _raw_post(as_owner, "/clientes", {**FORM, "csrf_token": token or ""})
    assert r.status_code in (302, 303), r.text
    names = [c["full_name"] for c in as_owner.get("/api/v1/clients").json()]
    assert "Familia Formulario" in names


def test_form_post_with_wrong_token_is_rejected_in_spanish(as_owner: ApiClient) -> None:
    r = _raw_post(as_owner, "/clientes", {**FORM, "csrf_token": "falso"})
    assert r.status_code == 403
    assert "Recarga la página" in r.text and r.headers["content-type"].startswith("text/plain")


def test_api_without_token_gets_json_error(as_owner: ApiClient) -> None:
    r = TestClient.request(as_owner, "POST", "/api/v1/clients", json=FORM)
    assert r.status_code == 403 and r.json()["error"]["code"] == "CSRF_FAILED"
