"""Pasos reutilizables para pruebas de API (ejecutan la app completa)."""

from __future__ import annotations

from typing import Any

from tests.conftest import ApiClient, login


def make_client_with_student(c: ApiClient) -> tuple[int, int]:
    r = c.post("/api/v1/clients", json={"full_name": "Familia Pérez", "phone": "3001234567"})
    assert r.status_code == 201, r.text
    client_id = r.json()["id"]
    r = c.post(f"/api/v1/clients/{client_id}/students",
               json={"full_name": "Laura Pérez", "birth_date": "1999-01-01",
                     "consent_date": "2026-05-01"})
    assert r.status_code == 201, r.text
    return client_id, r.json()["id"]


def make_package(c: ApiClient, tutor_ids: list[int], hours: float = 4) -> int:
    client_id, student_id = make_client_with_student(c)
    r = c.post("/api/v1/packages", json={"client_id": client_id, "package_type": "INDIVIDUAL",
                                         "hours": hours, "student_ids": [student_id],
                                         "tutor_ids": tutor_ids})
    assert r.status_code == 201, r.text
    return int(r.json()["id"])


def register(c: ApiClient, package_id: int, minutes: int = 120, modality: str = "IN_PERSON",
             materials: str = "8000", day: str = "2026-05-10") -> Any:
    return c.post("/api/v1/sessions", json={
        "package_id": package_id, "session_date": day, "duration_minutes": minutes,
        "modality": modality, "materials_amount": materials})


def approved_invoice(c: ApiClient, users: dict[str, int]) -> dict[str, Any]:
    """Dueña crea paquete; Ana registra; Luis verifica y aprueba. Devuelve la factura."""
    login(c, "duena@example.com")
    package_id = make_package(c, [users["tutor"]], hours=10)
    login(c, "ana@example.com")
    r = register(c, package_id)
    assert r.status_code == 201, r.text
    session_id, cut_id = r.json()["id"], r.json()["cut"]["id"]
    login(c, "luis@example.com")
    r = c.put(f"/api/v1/sessions/{session_id}/checks",
              json={"planning_verified": True, "feedback_verified": True})
    assert r.status_code == 200, r.text
    r = c.post(f"/api/v1/cuts/{cut_id}/tutors/{users['tutor']}/approve")
    assert r.status_code == 200, r.text
    invoice = r.json()["invoice"]
    assert invoice is not None
    return {"invoice": invoice, "session_id": session_id, "cut_id": cut_id,
            "package_id": package_id}
