"""Job: recordatorio el día límite de registro a tutores sin clases (FR-031)."""

from __future__ import annotations

from app.core.container import AppServices, Container
from app.jobs.base import job_container
from app.modules.notifications.schemas import NotificationType
from app.shared.dates import format_date


class RegistrationReminderJob:
    name = "registration_reminder"

    def __init__(self, services: AppServices) -> None:
        self._services = services

    def run(self) -> list[str]:
        with job_container(self._services) as c:
            return self.run_with(c)

    @staticmethod
    def run_with(c: Container) -> list[str]:
        lines = []
        for cut in c.cuts.reminder_due():
            with_sessions = c.sessions.tutors_with_sessions(cut.id)
            targets = [t.id for t in c.users.active_tutors() if t.id not in with_sessions]
            c.notifications.notify(
                targets, NotificationType.REGISTRATION_REMINDER, "Hoy vence el registro de clases",
                f"Hoy {format_date(cut.registration_deadline)} es el último día para registrar "
                f"las clases del corte del {format_date(cut.cut_date)}. Aún no tienes clases "
                f"registradas en este corte.", link_path="/tutor/clases/nueva")
            c.cuts.mark_reminder_sent(cut.id)
            lines.append(f"Recordatorio del corte {format_date(cut.cut_date)}: "
                         f"{len(targets)} tutores notificados")
        return lines or ["Sin recordatorios pendientes hoy"]
