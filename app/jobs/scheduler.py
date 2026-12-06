"""Programador de jobs (APScheduler) con recuperación al arrancar (research.md)."""

from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.container import AppServices
from app.jobs.approval_deadline import ApprovalDeadlineJob
from app.jobs.registration_reminder import RegistrationReminderJob

logger = logging.getLogger("tutorela.jobs")


def run_daily_jobs(services: AppServices) -> list[str]:
    """Ejecuta todos los jobs diarios (idempotentes). Usado por el CLI y al arrancar."""
    lines: list[str] = []
    for job in (ApprovalDeadlineJob(services), RegistrationReminderJob(services)):
        try:
            lines.extend(job.run())
        except Exception as exc:  # noqa: BLE001 - un job fallido no detiene a los demás
            lines.append(f"{job.name}: error ({type(exc).__name__})")
    return lines


def start_scheduler(services: AppServices) -> BackgroundScheduler:
    tz = services.settings.tz
    scheduler = BackgroundScheduler(timezone=tz)
    scheduler.add_job(lambda: ApprovalDeadlineJob(services).run(),
                      CronTrigger(hour=0, minute=5, timezone=tz), id="approval_deadline",
                      max_instances=1, coalesce=True, misfire_grace_time=3600)
    scheduler.add_job(lambda: RegistrationReminderJob(services).run(),
                      CronTrigger(hour=7, minute=0, timezone=tz), id="registration_reminder",
                      max_instances=1, coalesce=True, misfire_grace_time=6 * 3600)
    scheduler.start()
    # Recuperación: si el servidor estuvo apagado a la hora programada.
    for line in run_daily_jobs(services):
        logger.info("startup_job", extra={"result": line})
    return scheduler
