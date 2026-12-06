"""Repositorio SQLAlchemy de clases (excluye borrados lógicos)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.modules.sessions.interfaces import ISessionRepository
from app.modules.sessions.models import SessionStatus, TutoringSession


def _alive() -> Select[TutoringSession]:
    return select(TutoringSession).where(TutoringSession.deleted_at.is_(None))


class SqlSessionRepository(ISessionRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, entity_id: int) -> TutoringSession | None:
        return self._s.scalar(_alive().where(TutoringSession.id == entity_id))

    def get_for_update(self, session_id: int) -> TutoringSession | None:
        return self._s.scalar(_alive().where(TutoringSession.id == session_id)
                              .with_for_update())

    def add(self, entity: TutoringSession) -> TutoringSession:
        self._s.add(entity)
        self._s.flush()
        return entity

    def list_by_tutor(self, tutor_id: int, cut_id: int | None = None,
                      statuses: list[SessionStatus] | None = None,
                      limit: int = 200) -> list[TutoringSession]:
        stmt = _alive().where(TutoringSession.tutor_id == tutor_id)
        if cut_id is not None:
            stmt = stmt.where(TutoringSession.cut_id == cut_id)
        if statuses:
            stmt = stmt.where(TutoringSession.status.in_(statuses))
        stmt = stmt.order_by(TutoringSession.session_date.desc(), TutoringSession.id.desc())
        return list(self._s.scalars(stmt.limit(limit)))

    def list_by_cut(self, cut_id: int, tutor_id: int | None = None,
                    statuses: list[SessionStatus] | None = None) -> list[TutoringSession]:
        stmt = _alive().where(TutoringSession.cut_id == cut_id)
        if tutor_id is not None:
            stmt = stmt.where(TutoringSession.tutor_id == tutor_id)
        if statuses:
            stmt = stmt.where(TutoringSession.status.in_(statuses))
        return list(self._s.scalars(stmt.order_by(TutoringSession.tutor_id,
                                                  TutoringSession.session_date)))

    def list_by_invoice(self, invoice_id: int) -> list[TutoringSession]:
        return list(self._s.scalars(_alive().where(TutoringSession.invoice_id == invoice_id)
                                    .order_by(TutoringSession.session_date)))

    def list_between(self, start: date, end: date) -> list[TutoringSession]:
        return list(self._s.scalars(_alive().where(TutoringSession.session_date >= start,
                                                   TutoringSession.session_date <= end)))
