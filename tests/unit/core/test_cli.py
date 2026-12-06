"""Comandos de consola: create-owner y reset-password."""

from typing import Any

import pytest

from app import cli


@pytest.fixture
def cli_services(services: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    import app.main

    monkeypatch.setattr(app.main, "build_services", lambda: services)
    return services


def _login(app_client: Any, email: str, password: str) -> int:
    app_client.get("/login")
    return int(app_client.post("/api/v1/auth/login",
                               json={"email": email, "password": password}).status_code)


def test_create_owner_then_reset_password(cli_services: Any, client: Any, capsys: Any) -> None:
    assert cli.main(["create-owner", "--email", "Duena@Example.com", "--name", "Dueña Demo",
                     "--document", "1000000000", "--password", "ClaveInicial1"]) == 0
    assert _login(client, "duena@example.com", "ClaveInicial1") == 204
    assert cli.main(["reset-password", "--email", "duena@example.com",
                     "--password", "ClaveNueva123"]) == 0
    assert "Contraseña actualizada" in capsys.readouterr().out
    assert _login(client, "duena@example.com", "ClaveInicial1") == 401
    assert _login(client, "duena@example.com", "ClaveNueva123") == 204


def test_reset_password_unknown_email(cli_services: Any, capsys: Any) -> None:
    assert cli.main(["reset-password", "--email", "nadie@example.com",
                     "--password", "ClaveNueva123"]) == 1
    assert "No existe una cuenta de Dueña" in capsys.readouterr().err


def test_ask_password_requires_matching_confirmation(monkeypatch: pytest.MonkeyPatch,
                                                     capsys: Any) -> None:
    answers = iter(["corta", "ClaveLarga123", "Distinta1234", "ClaveLarga123", "ClaveLarga123"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(answers))
    assert cli._ask_password(allow_generate=False) == "ClaveLarga123"
    out = capsys.readouterr().out
    assert "al menos 10" in out and "no coinciden" in out


def test_seed_demo_creates_full_scenario(cli_services: Any, client: Any, capsys: Any) -> None:
    assert cli.main(["create-owner", "--email", "duena@example.com", "--name", "Dueña Demo",
                     "--document", "1000000000", "--password", "ClaveInicial1"]) == 0
    assert cli.main(["seed-demo"]) == 0
    out = capsys.readouterr().out
    assert "ana.demo@example.com" in out and "Demo12345!" in out
    assert cli.main(["seed-demo"]) == 1  # no duplica
    assert "ya existen" in capsys.readouterr().err

    assert _login(client, "duena@example.com", "ClaveInicial1") == 204
    statuses = sorted(i["status"] for i in client.get("/api/v1/invoices").json())
    assert statuses == ["FIRMADA_SUBIDA", "PAGADA", "RECHAZADA"]
    assert len(client.get("/api/v1/packages/alerts").json()) == 1
    assert client.get("/api/v1/dashboard/summary").status_code == 200
    assert _login(client, "ana.demo@example.com", "Demo12345!") == 204
    assert client.get("/api/v1/notifications/unread-count").json()["count"] >= 3
