"""Ejecución de jobs con su propia transacción (un Container por job)."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from app.core.container import AppServices, Container

logger = logging.getLogger("tutorela.jobs")


@contextmanager
def job_container(services: AppServices) -> Iterator[Container]:
    session = services.db.new_session()
    try:
        yield Container(services, session)
        session.commit()
    except Exception:
        session.rollback()
        logger.exception("job_failed")
        raise
    finally:
        session.close()
