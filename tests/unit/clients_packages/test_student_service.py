from datetime import date

import pytest

from app.core.audit import InMemoryAuditLogger
from app.core.exceptions import BusinessRuleViolation, FileRejected, PermissionDenied
from app.core.security.rbac import Principal, Role
from app.modules.clients_packages.schemas import (
    ClientCreate,
    GuardianCreate,
    StudentCreate,
)
from app.modules.clients_packages.services import ClientService, StudentService
from tests.fakes.clients import (
    InMemoryClientRepository,
    InMemoryGuardianRepository,
    InMemoryStudentRepository,
)
from tests.fakes.infra import FakeClock, InMemoryFileStorage
from tests.fakes.settings import InMemorySettingRepository, seed_settings

OWNER = Principal(id=1, role=Role.OWNER, full_name="Dueña")
ACCOUNTANT = Principal(id=2, role=Role.ACCOUNTANT, full_name="Luis")
TODAY = date(2026, 5, 10)


@pytest.fixture
def env():  # type: ignore[no-untyped-def]
    from datetime import datetime

    from app.modules.settings.services import SettingsService

    clients, guardians, students = (InMemoryClientRepository(), InMemoryGuardianRepository(),
                                    InMemoryStudentRepository())
    audit = InMemoryAuditLogger()
    clock = FakeClock(datetime(2026, 5, 10, 15), TODAY)
    srepo = InMemorySettingRepository()
    seed_settings(srepo, datetime(2026, 1, 1))
    settings = SettingsService(srepo, audit, now=clock.now_utc)
    storage = InMemoryFileStorage()
    client_svc = ClientService(clients, guardians, audit)
    student_svc = StudentService(students, clients, guardians, storage, settings, audit,
                                 clock=clock)
    client = client_svc.create(OWNER, ClientCreate(full_name="Familia Pérez",
                                                   phone="3001234567"))
    return client_svc, student_svc, client, storage


def _guardian(client_svc, client_id):  # type: ignore[no-untyped-def]
    return client_svc.add_guardian(OWNER, client_id, GuardianCreate(
        full_name="María Pérez", document_type="CC", document_number="52123456",
        relationship="Madre", phone="3009876543", email="maria@example.com"))


def test_minor_without_guardian_rejected(env) -> None:  # type: ignore[no-untyped-def]
    _, students, client, _ = env
    with pytest.raises(BusinessRuleViolation) as exc:
        students.create(OWNER, client.id, StudentCreate(
            full_name="Tomás Pérez", birth_date=date(2014, 3, 1), consent_date=TODAY))
    assert exc.value.code == "MINOR_REQUIRES_GUARDIAN"


def test_minor_with_guardian_accepted(env) -> None:  # type: ignore[no-untyped-def]
    clients, students, client, _ = env
    g = _guardian(clients, client.id)
    s = students.create(OWNER, client.id, StudentCreate(
        full_name="Tomás  Pérez", birth_date=date(2014, 3, 1), consent_date=TODAY,
        guardian_id=g.id))
    assert s.is_minor_at_registration is True
    assert s.guardian_id == g.id
    assert s.full_name == "Tomás Pérez"


def test_missing_consent_date_rejected(env) -> None:  # type: ignore[no-untyped-def]
    _, students, client, _ = env
    with pytest.raises(BusinessRuleViolation) as exc:
        students.create(OWNER, client.id, StudentCreate(
            full_name="Laura Gómez", birth_date=date(1998, 1, 1), consent_date=None))
    assert exc.value.code == "CONSENT_DATE_REQUIRED"


def test_future_consent_date_rejected(env) -> None:  # type: ignore[no-untyped-def]
    _, students, client, _ = env
    with pytest.raises(BusinessRuleViolation) as exc:
        students.create(OWNER, client.id, StudentCreate(
            full_name="Laura Gómez", birth_date=date(1998, 1, 1),
            consent_date=date(2026, 6, 1)))
    assert exc.value.code == "INVALID_CONSENT_DATE"


def test_guardian_from_other_client_rejected(env) -> None:  # type: ignore[no-untyped-def]
    clients, students, client, _ = env
    other = clients.create(OWNER, ClientCreate(full_name="Otra familia", phone="3001112233"))
    g = _guardian(clients, other.id)
    with pytest.raises(BusinessRuleViolation) as exc:
        students.create(OWNER, client.id, StudentCreate(
            full_name="Tomás", birth_date=date(2014, 3, 1), consent_date=TODAY,
            guardian_id=g.id))
    assert exc.value.code == "GUARDIAN_CLIENT_MISMATCH"


def test_adult_without_guardian_accepted(env) -> None:  # type: ignore[no-untyped-def]
    _, students, client, _ = env
    s = students.create(OWNER, client.id, StudentCreate(
        full_name="Laura Gómez", birth_date=date(1998, 1, 1), consent_date=TODAY))
    assert s.is_minor_at_registration is False


def test_turns_18_exactly_today_is_adult(env) -> None:  # type: ignore[no-untyped-def]
    _, students, client, _ = env
    s = students.create(OWNER, client.id, StudentCreate(
        full_name="Juan", birth_date=date(2008, 5, 10), consent_date=TODAY))
    assert s.is_minor_at_registration is False


def test_only_owner_creates_students(env) -> None:  # type: ignore[no-untyped-def]
    _, students, client, _ = env
    with pytest.raises(PermissionDenied):
        students.create(ACCOUNTANT, client.id, StudentCreate(
            full_name="Laura", birth_date=date(1998, 1, 1), consent_date=TODAY))


def test_consent_support_pdf_stored(env) -> None:  # type: ignore[no-untyped-def]
    _, students, client, storage = env
    s = students.create(OWNER, client.id, StudentCreate(
        full_name="Laura", birth_date=date(1998, 1, 1), consent_date=TODAY))
    students.attach_consent_support(OWNER, s.id, b"%PDF-1.4 autorizacion", "autorizacion.pdf")
    assert any(p.startswith("consents/") for p in storage.files)


def test_consent_support_invalid_file_rejected(env) -> None:  # type: ignore[no-untyped-def]
    _, students, client, _ = env
    s = students.create(OWNER, client.id, StudentCreate(
        full_name="Laura", birth_date=date(1998, 1, 1), consent_date=TODAY))
    with pytest.raises(FileRejected):
        students.attach_consent_support(OWNER, s.id, b"PK\x03\x04docx", "aut.pdf")


def test_update_student_keeps_rules(env) -> None:  # type: ignore[no-untyped-def]
    clients, students, client, _ = env
    s = students.create(OWNER, client.id, StudentCreate(
        full_name="Laura", birth_date=date(1998, 1, 1), consent_date=TODAY))
    with pytest.raises(BusinessRuleViolation):
        students.update(OWNER, s.id, StudentCreate(
            full_name="Laura", birth_date=date(2015, 1, 1), consent_date=TODAY))
