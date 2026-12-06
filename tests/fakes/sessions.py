from __future__ import annotations

from datetime import date

from app.modules.sessions.interfaces import ISessionRepository
from app.modules.sessions.models import SessionStatus, TutoringSession
from tests.fakes.infra import InMemoryRepository


class InMemorySessionRepository(InMemoryRepository[TutoringSession], ISessionRepository):
    def _alive(self) -> list[TutoringSession]:
        return [s for s in self.items.values() if s.deleted_at is None]

    def get(self, entity_id: int) -> TutoringSession | None:
        s = self.items.get(entity_id)
        return s if s is not None and s.deleted_at is None else None

    def get_for_update(self, session_id: int) -> TutoringSession | None:
        return self.get(session_id)

    def list_by_tutor(self, tutor_id: int, cut_id: int | None = None,
                      statuses: list[SessionStatus] | None = None,
                      limit: int = 200) -> list[TutoringSession]:
        items = [s for s in self._alive() if s.tutor_id == tutor_id
                 and (cut_id is None or s.cut_id == cut_id)
                 and (not statuses or s.status in statuses)]
        return sorted(items, key=lambda s: (s.session_date, s.id), reverse=True)[:limit]

    def list_by_cut(self, cut_id: int, tutor_id: int | None = None,
                    statuses: list[SessionStatus] | None = None) -> list[TutoringSession]:
        return [s for s in self._alive() if s.cut_id == cut_id
                and (tutor_id is None or s.tutor_id == tutor_id)
                and (not statuses or s.status in statuses)]

    def list_by_invoice(self, invoice_id: int) -> list[TutoringSession]:
        return [s for s in self._alive() if s.invoice_id == invoice_id]

    def list_between(self, start: date, end: date) -> list[TutoringSession]:
        return [s for s in self._alive() if start <= s.session_date <= end]
