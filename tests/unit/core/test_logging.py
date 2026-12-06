import json
import logging

from app.core.logging import JsonFormatter, redact


def _format(msg: str, **extra: object) -> dict[str, object]:
    record = logging.LogRecord("tutorela.test", logging.INFO, __file__, 1, msg, None, None)
    record.__dict__.update(extra)
    return json.loads(JsonFormatter().format(record))


def test_redacts_emails_documents_and_phones() -> None:
    text = redact("Usuario ana@example.com cédula 1.020.304.050 tel 300 123 4567 corte 15")
    assert "ana@" not in text and "304" not in text and "4567" not in text
    assert "corte 15" in text


def test_only_whitelisted_extra_fields() -> None:
    out = _format("request", path="/clientes/{client_id}", status=200, user_id=7,
                  email="ana@example.com", document_number="1020304050")
    assert out["path"] == "/clientes/{client_id}" and out["user_id"] == 7
    assert "email" not in out and "document_number" not in out
    assert out["level"] == "INFO" and out["logger"] == "tutorela.test"


def test_request_log_has_no_pii(client, users, caplog) -> None:  # type: ignore[no-untyped-def]
    caplog.set_level(logging.INFO, logger="tutorela.request")
    client.get("/login")
    client.post("/api/v1/auth/login", json={"email": "ana@example.com", "password": "Clave12345!"})
    records = [r for r in caplog.records if r.name == "tutorela.request"]
    assert records and records[-1].__dict__["path"] == "/api/v1/auth/login"
    for r in records:
        line = JsonFormatter().format(r)
        assert "ana@example.com" not in line and "Clave12345" not in line
