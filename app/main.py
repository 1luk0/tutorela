"""Punto de entrada FastAPI de Tutorela (monolito modular)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.config import Settings, get_settings
from app.core.container import AppServices, Container
from app.core.database import Database
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.request_context import RequestContextMiddleware
from app.core.security.csrf import CsrfMiddleware
from app.core.security.headers import SecurityHeadersMiddleware
from app.core.templating import build_templates
from app.shared.pdf.reportlab_generator import ReportLabPdfGenerator
from app.shared.storage.local_storage import LocalFileStorage

STATIC_DIR = Path(__file__).resolve().parent / "static"


def build_services(settings: Settings | None = None) -> AppServices:
    settings = settings or get_settings()
    return AppServices(settings=settings, db=Database(settings.database_url),
                       storage=LocalFileStorage(settings.storage_root),
                       pdf=ReportLabPdfGenerator())


def _include_routers(app: FastAPI) -> None:
    from app.modules.auth import router as auth_api
    from app.modules.auth import views as auth_views
    from app.modules.billing_cuts import router as cuts_api
    from app.modules.billing_cuts import views as cuts_views
    from app.modules.clients_packages import router as clients_api
    from app.modules.clients_packages import views as clients_views
    from app.modules.dashboard import router as dashboard_api
    from app.modules.dashboard import views as dashboard_views
    from app.modules.notifications import router as notifications_api
    from app.modules.notifications import views as notifications_views
    from app.modules.sessions import router as sessions_api
    from app.modules.sessions import views as sessions_views
    from app.modules.settings import router as settings_api
    from app.modules.settings import views as settings_views
    from app.modules.users import router as users_api
    from app.modules.users import views as users_views

    for module in (auth_api, users_api, settings_api, clients_api, sessions_api, cuts_api,
                   notifications_api, dashboard_api, auth_views, users_views, settings_views,
                   clients_views, sessions_views, cuts_views, notifications_views,
                   dashboard_views):
        app.include_router(module.router)


def create_app(services: AppServices | None = None, run_scheduler: bool = True) -> FastAPI:
    services = services or build_services()
    settings = services.settings
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        scheduler = None
        if run_scheduler:
            from app.jobs.scheduler import start_scheduler

            scheduler = start_scheduler(services)
        yield
        if scheduler is not None:
            scheduler.shutdown(wait=False)

    app = FastAPI(title="Tutorela", version="0.1.0", lifespan=lifespan,
                  docs_url="/docs" if settings.docs_enabled else None,
                  redoc_url=None,
                  openapi_url="/openapi.json" if settings.docs_enabled else None)
    app.state.services = services
    app.state.templates = build_templates()

    # Orden: el último agregado es el más externo.
    app.add_middleware(RequestContextMiddleware, services=services,
                       container_factory=Container,
                       secure_cookies=not settings.is_development)
    app.add_middleware(CsrfMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, enable_hsts=not settings.is_development)

    register_exception_handlers(app)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    _include_routers(app)
    return app
