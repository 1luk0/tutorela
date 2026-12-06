import pytest

from tests.conftest import ApiClient, login

pytestmark = pytest.mark.api


def test_manual_notice_and_read(client: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    login(client, "luis@example.com")
    r = client.post("/api/v1/notifications/send", json={
        "tutor_ids": [users["tutor"], users["tutor2"]], "title": "Novedad",
        "message": "Recuerda registrar la clase del martes"})
    assert r.status_code == 201 and r.json()["sent"] == 2
    login(client, "ana@example.com")
    assert client.get("/api/v1/notifications/unread-count").json() == {"count": 1}
    nid = client.get("/api/v1/notifications").json()[0]["id"]
    login(client, "pedro@example.com")
    assert client.post(f"/api/v1/notifications/{nid}/read").status_code == 404
    assert client.post("/api/v1/notifications/read-all").json() == {"updated": 1}
    login(client, "ana@example.com")
    assert client.post(f"/api/v1/notifications/{nid}/read").json()["is_read"] is True
    assert client.get("/api/v1/notifications/unread-count").json() == {"count": 0}


def test_tutor_cannot_send(as_tutor: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    r = as_tutor.post("/api/v1/notifications/send", json={
        "tutor_ids": [users["tutor2"]], "title": "Hola", "message": "Mensaje"})
    assert r.status_code == 403
