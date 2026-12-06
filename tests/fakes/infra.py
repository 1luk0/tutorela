"""Dobles de prueba de infraestructura compartida."""

import itertools
from datetime import UTC, date, datetime, timedelta
from typing import Any, Generic, TypeVar

from app.core.exceptions import NotFound
from app.shared.interfaces import IFileStorage, IPdfGenerator, PdfDocument

T = TypeVar("T")


class InMemoryRepository(Generic[T]):
    """Repositorio en memoria: asigna ids y guarda entidades en un dict."""

    def __init__(self) -> None:
        self.items: dict[int, T] = {}
        self._ids = itertools.count(1)
        self.now: Any = lambda: datetime.now(UTC).replace(tzinfo=None)

    def get(self, entity_id: int) -> T | None:
        return self.items.get(entity_id)

    def add(self, entity: T) -> T:
        if getattr(entity, "id", None) is None:
            entity.id = next(self._ids)  # type: ignore[attr-defined]
        self.items[entity.id] = entity  # type: ignore[attr-defined]
        self._defaults(entity)
        return entity

    def all(self) -> list[T]:
        return list(self.items.values())

    def _defaults(self, entity: Any) -> None:
        # Simula defaults de columnas que SQLAlchemy aplicaría al hacer flush.
        table = getattr(entity, "__table__", None)
        if table is None:
            return
        for stamp in ("created_at", "updated_at"):
            if stamp in table.columns and getattr(entity, stamp, None) is None:
                setattr(entity, stamp, self.now())
        for column in table.columns:
            if getattr(entity, column.key, None) is None and column.default is not None \
                    and column.default.is_scalar:
                setattr(entity, column.key, column.default.arg)


class InMemoryFileStorage(IFileStorage):
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self._ids = itertools.count(1)

    def save(self, content: bytes, folder: str, extension: str) -> str:
        path = f"{folder}/{next(self._ids)}.{extension}"
        self.files[path] = content
        return path

    def open(self, path: str) -> bytes:
        if path not in self.files:
            raise NotFound("Archivo no encontrado.")
        return self.files[path]

    def delete(self, path: str) -> None:
        self.files.pop(path, None)

    def exists(self, path: str) -> bool:
        return path in self.files


class FakePdfGenerator(IPdfGenerator):
    def __init__(self) -> None:
        self.rendered: list[PdfDocument] = []

    def render(self, document: PdfDocument) -> bytes:
        self.rendered.append(document)
        return b"%PDF-1.4 fake " + document.title.encode()


class FakeClock:
    """Reloj controlable: `now` en UTC sin zona; `today` es la fecha local fijada."""

    def __init__(self, now_utc: datetime | None = None, today: date | None = None) -> None:
        self._now = now_utc or datetime(2026, 5, 10, 15, 0, 0)
        self._today = today or (self._now - timedelta(hours=5)).date()

    def now_utc(self) -> datetime:
        return self._now

    def today(self) -> date:
        return self._today

    def set(self, now_utc: datetime, today: date | None = None) -> None:
        self._now = now_utc
        self._today = today or (now_utc - timedelta(hours=5)).date()
