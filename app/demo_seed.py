"""Datos de demostración para ver la aplicación con contenido (`python -m app.cli seed-demo`).

Todo se crea a través de los servicios, de modo que se aplican las mismas reglas de negocio que
en la interfaz: cálculo de honorarios, saldos y alertas de deuda, aplazamientos, consecutivos de
cuentas de cobro, auditoría y notificaciones. Los nombres son ficticios y los correos usan el
dominio reservado example.com.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from app.core.exceptions import Conflict
from app.core.security.rbac import SYSTEM, Principal, Role
from app.modules.clients_packages.models import PackageType
from app.modules.clients_packages.schemas import (
    ClientCreate,
    GuardianCreate,
    PackageCreate,
    StudentCreate,
)
from app.modules.notifications.schemas import ManualNotice
from app.modules.sessions.schemas import ChecksUpdate, SessionCreate
from app.modules.users.schemas import UserCreate

DEMO_PASSWORD = "Demo12345!"
DEMO_DOMAIN = "example.com"
SIGNED_PDF = b"%PDF-1.4\n% Cuenta de cobro firmada (demo)\n%%EOF\n"


@dataclass
class DemoSummary:
    accounts: list[tuple[str, str]] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)


def _owner(c: Any) -> Principal:
    owners = c.users.list(SYSTEM, role=Role.OWNER)
    if not owners:
        raise Conflict("Primero cree la cuenta de la Dueña con `create-owner`.")
    o = owners[0]
    return Principal(id=o.id, role=Role.OWNER, full_name=o.full_name)


def seed_demo(c: Any) -> DemoSummary:
    """Crea el conjunto de demostración. Falla con Conflict si ya existe."""
    owner = _owner(c)
    if any(u.email.endswith(f".demo@{DEMO_DOMAIN}") for u in c.users.list(SYSTEM)):
        raise Conflict("Los datos de demostración ya existen.")
    out = DemoSummary()

    # ---------------- usuarios ----------------
    def user(role: Role, name: str, slug: str, doc: str, phone: str) -> Principal:
        email = f"{slug}.demo@{DEMO_DOMAIN}"
        created = c.users.create(owner, UserCreate(role=role, full_name=name,
                                                   document_number=doc, email=email,
                                                   phone=phone))
        c.auth.change_password(created.user.id, created.temporary_password, DEMO_PASSWORD)
        out.accounts.append((role.label, email))
        return Principal(id=created.user.id, role=role, full_name=name)

    luis = user(Role.ACCOUNTANT, "Luis Martínez", "luis", "80123456", "3105550101")
    ana = user(Role.TUTOR, "Ana Gómez", "ana", "1020304050", "3115550102")
    pedro = user(Role.TUTOR, "Pedro Ruiz", "pedro", "1030405060", "3125550103")
    camila = user(Role.TUTOR, "Camila Torres", "camila", "1040506070", "3135550104")
    julian = user(Role.TUTOR, "Julián Herrera", "julian", "1050607080", "3145550105")

    # ---------------- clientes, acudientes y estudiantes ----------------
    today: date = c.clock.today()
    consent = today - timedelta(days=20)

    def client(name: str, doc: str, phone: str) -> int:
        return int(c.clients.create(owner, ClientCreate(full_name=name, document_number=doc,
                                                        phone=phone)).id)

    def guardian(client_id: int, name: str, doc: str, rel: str) -> int:
        return int(c.clients.add_guardian(owner, client_id, GuardianCreate(
            full_name=name, document_type="CC", document_number=doc, relationship=rel,
            phone="3205550199", email=f"{doc}.acudiente@{DEMO_DOMAIN}")).id)

    def student(client_id: int, name: str, birth: date, guardian_id: int | None = None) -> int:
        return int(c.students.create(owner, client_id, StudentCreate(
            full_name=name, birth_date=birth, consent_date=consent,
            guardian_id=guardian_id)).id)

    perez = client("Familia Pérez", "52111222", "3001110001")
    maria = guardian(perez, "María Pérez", "52111222", "Madre")
    laura = student(perez, "Laura Pérez", date(2004, 3, 14))
    tomas = student(perez, "Tomás Pérez", date(2013, 8, 2), maria)

    rodriguez = client("Familia Rodríguez", "79222333", "3002220002")
    sofia = student(rodriguez, "Sofía Rodríguez", date(2003, 11, 30))

    castro = client("Familia Castro", "43333444", "3003330003")
    jorge = guardian(castro, "Jorge Castro", "43333444", "Padre")
    mateo = student(castro, "Mateo Castro", date(2011, 5, 19), jorge)

    lopez = client("Familia López", "39444555", "3004440004")
    valentina = student(lopez, "Valentina López", date(2005, 1, 9))
    out.lines.append("4 clientes, 5 estudiantes (2 menores con acudiente)")

    # ---------------- paquetes ----------------
    def package(client_id: int, students: list[int], tutors: list[int], hours: int,
                group: bool = False) -> int:
        return int(c.packages.create(owner, PackageCreate(
            client_id=client_id, package_type=PackageType.GROUP if group
            else PackageType.INDIVIDUAL, purchased_minutes=hours * 60,
            student_ids=students, tutor_ids=tutors)).id)

    p_perez = package(perez, [laura, tomas], [ana.id], 10, group=True)
    p_sofia = package(rodriguez, [sofia], [pedro.id], 4)
    p_mateo = package(castro, [mateo], [camila.id], 8)
    p_vale = package(lopez, [valentina], [julian.id, ana.id], 6)
    c.packages.mark_paid(owner, p_perez, today - timedelta(days=5))
    c.packages.mark_paid(owner, p_mateo, today - timedelta(days=3))
    out.lines.append("4 paquetes (1 grupal); 2 pagados y 2 pendientes de pago")

    # ---------------- clases del corte actual ----------------
    c.cuts.ensure_cuts()
    cut = c.cuts.current(owner)

    def day(n: int) -> date:  # n días atrás, sin salir del periodo del corte
        start: date = cut.period_start
        return max(start, today - timedelta(days=n))

    def register(tutor: Principal, package_id: int, n: int, minutes: int, modality: str,
                 materials: str = "0") -> int:
        return int(c.sessions.register(tutor, SessionCreate(
            package_id=package_id, session_date=day(n), duration_minutes=minutes,
            modality=modality, materials_amount=materials)).session.id)

    def check(session_id: int, planning: bool = True, feedback: bool = True) -> None:
        c.sessions.set_checks(luis, session_id,
                              ChecksUpdate(planning_verified=planning, feedback_verified=feedback))

    ana_s = [register(ana, p_perez, 5, 120, "IN_PERSON", "8000"),
             register(ana, p_perez, 3, 90, "VIRTUAL"),
             register(ana, p_perez, 1, 120, "IN_PERSON", "5000")]
    pedro_s = [register(pedro, p_sofia, 5, 120, "IN_PERSON"),
               register(pedro, p_sofia, 3, 120, "VIRTUAL", "4000"),
               register(pedro, p_sofia, 1, 90, "IN_PERSON")]  # deja el paquete en deuda
    camila_s = [register(camila, p_mateo, 4, 60, "VIRTUAL"),
                register(camila, p_mateo, 2, 120, "IN_PERSON", "10000")]
    julian_s = [register(julian, p_vale, 4, 90, "IN_PERSON", "3000"),
                register(julian, p_vale, 0, 60, "VIRTUAL")]
    out.lines.append(f"{len(ana_s + pedro_s + camila_s + julian_s)} clases en el corte del "
                     f"{cut.cut_date:%d/%m/%Y}; el paquete de Sofía queda en deuda (alerta)")

    # ---------------- auditoría y cuentas de cobro ----------------
    for s in ana_s + camila_s + pedro_s[:2]:
        check(s)
    check(pedro_s[2], planning=True, feedback=False)  # incompleta: se aplazará
    check(julian_s[0], planning=True, feedback=False)  # Julián queda sin aprobar

    def approve(tutor: Principal) -> int:
        result = c.cuts.approve_tutor(luis, cut.id, tutor.id)
        assert result.invoice is not None
        return int(result.invoice.id)

    inv_ana = approve(ana)
    c.invoices.upload_signed(ana, inv_ana, SIGNED_PDF, "cuenta-firmada.pdf")
    c.invoices.accept(luis, inv_ana)
    c.invoices.mark_paid(owner, inv_ana, today)

    inv_pedro = approve(pedro)  # 2 clases aprobadas, 1 aplazada al corte siguiente
    c.invoices.upload_signed(pedro, inv_pedro, SIGNED_PDF, "cuenta-firmada.pdf")

    inv_camila = approve(camila)
    c.invoices.upload_signed(camila, inv_camila, SIGNED_PDF, "cuenta-firmada.pdf")
    c.invoices.reject(luis, inv_camila,
                      "La firma no coincide con la de la cédula; por favor fírmala de nuevo.")
    out.lines.append("Cuentas de cobro: Ana PAGADA, Pedro FIRMADA (por revisar), "
                     "Camila RECHAZADA; Julián con clases pendientes de auditoría")

    c.notifications.send_manual(luis, ManualNotice(
        tutor_ids=[ana.id, pedro.id, camila.id, julian.id],
        title="Recordatorio de corte",
        message=f"Recuerden registrar sus clases antes del {cut.registration_deadline:%d/%m/%Y}."))
    out.lines.append("Notificaciones de cuentas generadas, rechazo, pago y un aviso manual")
    return out
