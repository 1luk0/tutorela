"""Fixtures comunes.

- Pruebas `api`: aplicación FastAPI completa. Usa MySQL si TEST_DATABASE_URL está definida
  (con migraciones Alembic); si no, SQLite en memoria con create_all (más rápido, sin MySQL).
- Pruebas `integration`: requieren MySQL (TEST_DATABASE_URL); se omiten si no está.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.container import AppServices, Container
from app.core.database import Base
from app.core.model_registry import import_all_models
from app.core.security.csrf import CSRF_COOKIE
from app.core.security.passwords import PasswordHasher
from app.core.security.rbac import Role
from app.modules.settings.models import SystemSetting
from app.modules.users.models import User
from tests.fakes.infra import FakeClock, FakePdfGenerator, InMemoryFileStorage
from tests.fakes.settings import DEFAULT_VALUES

# Del entorno o del .env (TEST_DATABASE_URL o DB_TEST_NAME + DB_*).
TEST_DB_URL = os.environ.get("TEST_DATABASE_URL") or Settings().test_database_url
_HASHER = PasswordHasher()
_PASSWORD_HASH_CACHE: dict[str, str] = {}


def _hash(password: str) -> str:
    if password not in _PASSWORD_HASH_CACHE:
        _PASSWORD_HASH_CACHE[password] = _HASHER.hash(password)
    return _PASSWORD_HASH_CACHE[password]


class TestDatabase:
    """Base de datos de pruebas compatible con la interfaz de app.core.database.Database."""

    def __init__(self, engine: Any) -> None:
        self.engine = engine
        self.session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    def new_session(self) -> Session:
        return self.session_factory()


def _sqlite_engine() -> Any:
    import_all_models()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):  # type: ignore[no-untyped-def]
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    return engine


@pytest.fixture(scope="session")
def mysql_engine() -> Iterator[Any]:
    if not TEST_DB_URL:
        pytest.skip("TEST_DATABASE_URL no definida: se omiten pruebas contra MySQL.")
    from alembic import command
    from alembic.config import Config

    import_all_models()
    engine = create_engine(TEST_DB_URL, future=True)
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(text(f"DROP TABLE IF EXISTS `{table.name}`"))
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    cfg = Config("alembic.ini")
    cfg.attributes["database_url"] = TEST_DB_URL
    command.upgrade(cfg, "head")
    yield engine
    engine.dispose()


def _clean_mysql(engine: Any) -> None:
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(text(f"DELETE FROM `{table.name}`"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(datetime(2026, 5, 10, 15, 0, 0), date(2026, 5, 10))


@pytest.fixture
def db(request: pytest.FixtureRequest) -> Iterator[TestDatabase]:
    if TEST_DB_URL:
        engine = request.getfixturevalue("mysql_engine")
        _clean_mysql(engine)
        yield TestDatabase(engine)
    else:
        engine = _sqlite_engine()
        yield TestDatabase(engine)
        engine.dispose()


@pytest.fixture
def services(db: TestDatabase, clock: FakeClock, tmp_path: Any) -> AppServices:
    settings = Settings(environment="test", database_url="sqlite://", secret_key="t" * 32,
                        storage_root=tmp_path)
    svc = AppServices(settings=settings, db=db, storage=InMemoryFileStorage(),  # type: ignore[arg-type]
                      pdf=FakePdfGenerator(), clock=clock)
    with db.new_session() as s:
        if not s.query(SystemSetting).count():
            for key, value in DEFAULT_VALUES.items():
                s.add(SystemSetting(setting_key=key.value, value=value,
                                    valid_from=datetime(2026, 1, 1), changed_by=None))
            s.commit()
    return svc


@pytest.fixture
def container_factory(services: AppServices) -> Iterator[Any]:
    """Abre contenedores sobre sesiones reales para preparar datos en pruebas de API."""
    sessions: list[Session] = []

    def make() -> Container:
        s = services.db.new_session()
        sessions.append(s)
        return Container(services, s)

    yield make
    for s in sessions:
        s.close()


class ApiClient(TestClient):
    """TestClient que envía automáticamente el token CSRF en métodos de escritura."""

    def request(self, method: str, url: Any, *args: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        if method.upper() not in {"GET", "HEAD", "OPTIONS"}:
            token = self.cookies.get(CSRF_COOKIE)
            if token is None:
                super().request("GET", "/login")
                token = self.cookies.get(CSRF_COOKIE)
            headers = dict(kwargs.pop("headers", None) or {})
            headers.setdefault("X-CSRF-Token", token or "")
            kwargs["headers"] = headers
        return super().request(method, url, *args, **kwargs)


@pytest.fixture
def app(services: AppServices) -> Any:
    from app.main import create_app

    return create_app(services, run_scheduler=False)


@pytest.fixture
def client(app: Any) -> Iterator[ApiClient]:
    with ApiClient(app, base_url="http://testserver", follow_redirects=False) as c:
        yield c


def create_user(services: AppServices, role: Role, email: str, password: str = "Clave12345!",
                name: str | None = None, document: str | None = None,
                active: bool = True, must_change: bool = False) -> int:
    with services.db.new_session() as s:
        n = s.query(User).count() + 1
        user = User(role=role, full_name=name or f"{role.label} {n}",
                    document_number=document or f"{90000000 + n}", email=email,
                    phone="3001234567", password_hash=_hash(password),
                    must_change_password=must_change, is_active=active)
        s.add(user)
        s.commit()
        return user.id


def login(client: ApiClient, email: str, password: str = "Clave12345!") -> None:
    client.cookies.clear()
    client.get("/login")
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 204, resp.text


@pytest.fixture
def users(services: AppServices) -> dict[str, int]:
    return {
        "owner": create_user(services, Role.OWNER, "duena@example.com", name="Dueña Demo"),
        "accountant": create_user(services, Role.ACCOUNTANT, "luis@example.com",
                                  name="Luis Auxiliar"),
        "tutor": create_user(services, Role.TUTOR, "ana@example.com", name="Ana Tutor",
                             document="1020304050"),
        "tutor2": create_user(services, Role.TUTOR, "pedro@example.com", name="Pedro Tutor"),
    }


@pytest.fixture
def as_owner(client: ApiClient, users: dict[str, int]) -> ApiClient:
    login(client, "duena@example.com")
    return client


@pytest.fixture
def as_accountant(client: ApiClient, users: dict[str, int]) -> ApiClient:
    login(client, "luis@example.com")
    return client


@pytest.fixture
def as_tutor(client: ApiClient, users: dict[str, int]) -> ApiClient:
    login(client, "ana@example.com")
    return client
