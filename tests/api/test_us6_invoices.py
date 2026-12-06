import pytest

from tests.api.flows import approved_invoice
from tests.conftest import ApiClient, login

pytestmark = pytest.mark.api
PDF = b"%PDF-1.4 firmado"


def test_invoice_lifecycle_and_permissions(client: ApiClient, users) -> None:  # type: ignore[no-untyped-def]
    inv = approved_invoice(client, users)["invoice"]
    iid = inv["id"]
    login(client, "pedro@example.com")
    assert client.get(f"/api/v1/invoices/{iid}/pdf").status_code in (403, 404)
    login(client, "ana@example.com")
    r = client.get(f"/api/v1/invoices/{iid}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    r = client.post(f"/api/v1/invoices/{iid}/signed",
                    files={"file": ("cuenta.pdf", b"PK\x03\x04docx", "application/pdf")})
    assert r.status_code == 415
    big = b"%PDF-" + b"0" * (5 * 1024 * 1024 + 1)
    r = client.post(f"/api/v1/invoices/{iid}/signed",
                    files={"file": ("cuenta.pdf", big, "application/pdf")})
    assert r.status_code == 413
    r = client.post(f"/api/v1/invoices/{iid}/signed",
                    files={"file": ("cuenta.pdf", PDF, "application/pdf")})
    assert r.status_code == 200 and r.json()["invoice"]["status"] == "FIRMADA_SUBIDA"
    login(client, "luis@example.com")
    r = client.post(f"/api/v1/invoices/{iid}/reject", json={"reason": "corto"})
    assert r.status_code == 422
    r = client.post(f"/api/v1/invoices/{iid}/reject",
                    json={"reason": "La firma no coincide con la cédula"})
    assert r.status_code == 200 and r.json()["invoice"]["status"] == "RECHAZADA"
    login(client, "ana@example.com")
    client.post(f"/api/v1/invoices/{iid}/signed",
                files={"file": ("cuenta2.pdf", PDF, "application/pdf")})
    login(client, "luis@example.com")
    assert client.post(f"/api/v1/invoices/{iid}/accept").status_code == 200
    r = client.post(f"/api/v1/invoices/{iid}/mark-paid", json={"disbursement_date": "2026-05-10"})
    assert r.status_code == 403
    login(client, "duena@example.com")
    r = client.post(f"/api/v1/invoices/{iid}/mark-paid", json={"disbursement_date": "2026-05-10"})
    assert r.status_code == 200 and r.json()["invoice"]["status"] == "PAGADA"
    assert len(r.json()["files"]) == 2
    login(client, "ana@example.com")
    sessions = client.get("/api/v1/sessions").json()
    assert {s["status"] for s in sessions} == {"LIQUIDADA"}
    unread = client.get("/api/v1/notifications?unread=true").json()
    assert {"INVOICE_GENERATED", "INVOICE_REJECTED", "INVOICE_PAID"} <= {n["type"] for n in unread}
