"""Contratos abstractos de infraestructura compartida (Principio II)."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Generic, TypeVar

T = TypeVar("T")


class IRepository(ABC, Generic[T]):
    """Contrato base de persistencia de una entidad."""

    @abstractmethod
    def get(self, entity_id: int) -> T | None: ...

    @abstractmethod
    def add(self, entity: T) -> T: ...


@dataclass
class PdfTable:
    headers: list[str]
    rows: list[list[str]]
    column_widths: list[float] | None = None


@dataclass
class PdfDocument:
    """Documento independiente del motor de PDF."""

    title: str
    subtitle: str | None = None
    header_lines: list[tuple[str, str]] = field(default_factory=list)
    tables: list[PdfTable] = field(default_factory=list)
    totals: list[tuple[str, str]] = field(default_factory=list)
    footer_lines: list[str] = field(default_factory=list)


class IPdfGenerator(ABC):
    @abstractmethod
    def render(self, document: PdfDocument) -> bytes: ...


class IFileStorage(ABC):
    @abstractmethod
    def save(self, content: bytes, folder: str, extension: str) -> str:
        """Guarda el contenido y devuelve una ruta interna relativa."""

    @abstractmethod
    def open(self, path: str) -> bytes: ...

    @abstractmethod
    def delete(self, path: str) -> None: ...

    @abstractmethod
    def exists(self, path: str) -> bool: ...
