"""Contratos del módulo sessions, incluido el puerto CutQueryPort (inversión de dependencias)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

from app.modules.sessions.models import SessionStatus, TutoringSession
from app.modules.sessions.schemas import CutRef
from app.shared.interfaces import IRepository


class CutQueryPort(ABC):
    """Lo implementa billing_cuts. Permite a sessions conocer cortes sin depender de él."""

    @abstractmethod
    def cut_for_registration(self, session_date: date, today: date) -> CutRef: ...

    @abstractmethod
    def get(self, cut_id: int) -> CutRef: ...

    @abstractmethod
    def next_cut(self, cut_id: int) -> CutRef: ...


class ISessionRepository(IRepository[TutoringSession]):
    """Todas las consultas excluyen las clases con borrado lógico."""

    @abstractmethod
    def get_for_update(self, session_id: int) -> TutoringSession | None: ...

    @abstractmethod
    def list_by_tutor(self, tutor_id: int, cut_id: int | None = None,
                      statuses: list[SessionStatus] | None = None,
                      limit: int = 200) -> list[TutoringSession]: ...

    @abstractmethod
    def list_by_cut(self, cut_id: int, tutor_id: int | None = None,
                    statuses: list[SessionStatus] | None = None) -> list[TutoringSession]: ...

    @abstractmethod
    def list_by_invoice(self, invoice_id: int) -> list[TutoringSession]: ...

    @abstractmethod
    def list_between(self, start: date, end: date) -> list[TutoringSession]: ...
