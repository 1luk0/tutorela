"""Renderiza cada página HTML por rol para detectar errores de plantilla."""

from typing import Any

import pytest

from tests.api.flows import approved_invoice
from tests.api.routes import iter_api_routes
from tests.conftest import ApiClient, login

pytestmark = pytest.mark.api

EMAILS = {"OWNER": "duena@example.com", "ACCOUNTANT": "luis@example.com",
          "TUTOR": "ana@example.com"}


def _html_get_routes(app: Any) -> list[str]:
    return [r.path for r in iter_api_routes(app) if "GET" in r.methods
            and not r.path.startswith("/api/") and r.path not in ("/logout",)]


def test_pages_render_for_every_role(client: ApiClient, app: Any, users) -> None:  # type: ignore[no-untyped-def]
    data = approved_invoice(client, users)
    login(client, "duena@example.com")
    clients = client.get("/api/v1/clients").json()
    client_id = clients[0]["id"]
    student_id = client.get(f"/api/v1/clients/{client_id}").json()["students"][0]["id"]
    ids = {"client_id": client_id, "student_id": student_id, "package_id": data["package_id"],
           "session_id": data["session_id"], "cut_id": data["cut_id"],
           "invoice_id": data["invoice"]["id"], "user_id": users["tutor"],
           "tid": users["tutor"], "tutor_id": users["tutor"], "id": data["package_id"],
           "key": "TUTOR_RATE_INDIVIDUAL"}
    failures = []
    for role, email in EMAILS.items():
        login(client, email)
        for path in _html_get_routes(app):
            if "{file_id}" in path or "{settlement_id}" in path:
                continue
            try:
                url = path.format(**ids)
            except KeyError as e:
                failures.append(f"sin id para {path}: {e}")
                continue
            resp = client.get(url, headers={"HX-Request": "true"} if "calcular" in url else {})
            if resp.status_code >= 500:
                failures.append(f"{role} {url} -> {resp.status_code}")
    assert len(_html_get_routes(app)) > 25
    assert failures == []
