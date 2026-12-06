"""Logging estructurado en JSON sin datos personales.

- Una línea JSON por evento: `ts`, `level`, `logger`, `msg` y los campos extra permitidos.
- Solo se aceptan campos extra de una lista blanca (ids, rutas, códigos, duraciones); nunca
  documentos, correos, teléfonos ni nombres.
- Como defensa adicional, `PiiRedactor` enmascara correos y secuencias de 6+ dígitos
  (cédulas, teléfonos) que lleguen dentro del mensaje.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
DIGITS_RE = re.compile(r"(?<![\w-])\+?\d[\d .-]{4,}\d(?![\w-])")
ALLOWED_EXTRA = frozenset({
    "event", "method", "path", "status", "duration_ms", "user_id", "role", "request_id",
    "error_code", "job", "cut_id", "invoice_id", "session_id", "package_id", "count",
})


def redact(text: str) -> str:
    text = EMAIL_RE.sub("[correo]", text)
    return DIGITS_RE.sub(lambda m: "[número]" if sum(ch.isdigit() for ch in m.group()) >= 6
                         else m.group(), text)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": redact(record.getMessage()),
        }
        for key in ALLOWED_EXTRA:
            if key in record.__dict__:
                payload[key] = record.__dict__[key]
        if record.exc_info and record.exc_info[0] is not None:
            payload["exc_type"] = record.exc_info[0].__name__
            payload["exc"] = redact(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    for h in list(root.handlers):
        if getattr(h, "_tutorela", False):
            root.removeHandler(h)
    handler._tutorela = True  # type: ignore[attr-defined]
    root.addHandler(handler)
    root.setLevel(level.upper())
    # uvicorn.access registra la IP y la query string: lo reemplaza el log propio de requests.
    logging.getLogger("uvicorn.access").disabled = True
