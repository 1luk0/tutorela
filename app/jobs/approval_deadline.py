"""Job diario: garantiza los cortes y cierra los que vencieron (FR-028)."""

from __future__ import annotations

from app.core.container import AppServices, Container
from app.jobs.base import job_container


class ApprovalDeadlineJob:
    name = "approval_deadline"

    def __init__(self, services: AppServices) -> None:
        self._services = services

    def run(self) -> list[str]:
        with job_container(self._services) as c:
            return self.run_with(c)

    @staticmethod
    def run_with(c: Container) -> list[str]:
        c.cuts.ensure_cuts()
        closed = c.cuts.close_expired()
        return [f"Cortes vencidos cerrados: {closed}"]
