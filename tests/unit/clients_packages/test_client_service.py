from datetime import date

import pytest

from app.core.exceptions import BusinessRuleViolation, Conflict, NotFound, PermissionDenied
from app.modules.clients_packages.models import PackageStatus, PackageType
from app.modules.clients_packages.schemas import (
    ClientCreate,
    GuardianCreate,
    PackageCreate,
    StudentCreate,
)
from tests.fakes.world import World

GUARDIAN = GuardianCreate(full_name="María Pérez", document_type="CC",
                          document_number="52123456", relationship="Madre",
                          phone="3009876543", email="maria@example.com")


@pytest.fixture
def w() -> World:
    return World()


def test_client_document_must_be_unique(w: World) -> None:
    a = w.clients.create(w.owner, ClientCreate(full_name="Familia Uno", phone="3001234567",
                                               document_number="900123"))
    with pytest.raises(Conflict):
        w.clients.create(w.owner, ClientCreate(full_name="Familia Dos", phone="3001234567",
                                               document_number="900123"))
    b = w.clients.create(w.owner, ClientCreate(full_name="Familia Dos", phone="3001234567"))
    with pytest.raises(Conflict):
        w.clients.update(w.owner, b.id, ClientCreate(full_name="Familia Dos",
                                                     phone="3001234567",
                                                     document_number="900123"))
    updated = w.clients.update(w.owner, a.id, ClientCreate(full_name="Familia Uno Editada",
                                                           phone="3001234567",
                                                           document_number="900123"))
    assert updated.full_name == "Familia Uno Editada"
    assert w.clients.name_of(a.id) == "Familia Uno Editada" and w.clients.name_of(999) == "—"


def test_client_listing_permissions_and_deactivation(w: World) -> None:
    c = w.make_client()
    assert [x.id for x in w.clients.list(w.accountant)] == [c.id]
    with pytest.raises(PermissionDenied):
        w.clients.list(w.tutor)
    with pytest.raises(PermissionDenied):
        w.clients.set_active(w.accountant, c.id, False)
    assert w.clients.set_active(w.owner, c.id, False).is_active is False
    with pytest.raises(NotFound):
        w.clients.get(w.owner, 999)


def test_inactive_client_cannot_buy_packages(w: World) -> None:
    c = w.make_client()
    s = w.make_student(c.id)
    w.clients.set_active(w.owner, c.id, False)
    with pytest.raises(BusinessRuleViolation) as exc:
        w.packages.create(w.owner, PackageCreate(
            client_id=c.id, package_type=PackageType.INDIVIDUAL, purchased_minutes=60,
            student_ids=[s.id], tutor_ids=[w.tutor_user.id]))
    assert exc.value.code == "CLIENT_INACTIVE"


def test_guardian_duplicates_and_listing(w: World) -> None:
    c = w.make_client()
    g = w.clients.add_guardian(w.owner, c.id, GUARDIAN)
    with pytest.raises(Conflict):
        w.clients.add_guardian(w.owner, c.id, GUARDIAN)
    assert [x.id for x in w.clients.guardians(w.accountant, c.id)] == [g.id]
    with pytest.raises(NotFound):
        w.clients.add_guardian(w.owner, 999, GUARDIAN)


def test_student_update_and_lookups(w: World) -> None:
    c = w.make_client()
    s = w.make_student(c.id)
    with pytest.raises(NotFound):
        w.students.create(w.owner, 999, StudentCreate(
            full_name="X Y", birth_date=date(1999, 1, 1), consent_date=w.clock.today()))
    with pytest.raises(NotFound):
        w.students.create(w.owner, c.id, StudentCreate(
            full_name="X Y", birth_date=date(1999, 1, 1), consent_date=w.clock.today(),
            guardian_id=999))
    out = w.students.update(w.owner, s.id, StudentCreate(
        full_name="Laura P. Gómez", birth_date=date(1999, 1, 1), consent_date=w.clock.today()))
    assert out.full_name == "Laura P. Gómez"
    assert w.students.get(w.accountant, s.id).id == s.id
    with pytest.raises(NotFound):
        w.students.get(w.owner, 999)
    with pytest.raises(NotFound):
        w.students.consent_support(w.owner, s.id)


def test_package_listing_and_reassignment(w: World) -> None:
    p = w.make_package(minutes=120)
    assert [x.id for x in w.packages.list(w.owner, status=PackageStatus.ACTIVE)] == [p.id]
    assert w.packages.get(w.accountant, p.id).id == p.id
    with pytest.raises(NotFound):
        w.packages.get(w.owner, 999)
    out = w.packages.reassign_tutors(w.owner, p.id, [w.tutor2_user.id])
    assert out.tutor_ids == [w.tutor2_user.id]
    with pytest.raises(PermissionDenied):
        w.packages.reassign_tutors(w.accountant, p.id, [w.tutor_user.id])
    assert w.audit.entries[-1]["action"] == "PACKAGE_TUTORS_CHANGED"
    with pytest.raises(NotFound):
        w.packages.mark_settlement_paid(w.owner, 999, w.clock.today())
