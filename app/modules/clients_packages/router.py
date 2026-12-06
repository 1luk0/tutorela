"""API de clientes, estudiantes y paquetes (/api/v1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import Response

from app.core.container import Container, get_container
from app.core.security.rbac import Permission, Principal, get_principal, require
from app.modules.clients_packages.models import PackageStatus
from app.modules.clients_packages.schemas import (
    ClientCreate,
    ClientDetail,
    ClientDTO,
    GuardianCreate,
    GuardianDTO,
    MarkPaidRequest,
    PackageCreate,
    PackageDTO,
    PackageRef,
    SettleDebtRequest,
    SettlementDTO,
    StudentCreate,
    StudentDTO,
    TutorAssignment,
)

router = APIRouter(prefix="/api/v1", tags=["clients_packages"])
VIEW_CLIENTS = require(Permission.VIEW_CLIENTS)
MANAGE_CLIENTS = require(Permission.MANAGE_CLIENTS)
MANAGE_PACKAGES = require(Permission.MANAGE_PACKAGES)
CONTENT_TYPES = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}


# ---------------- clientes ----------------
@router.get("/clients", response_model=list[ClientDTO])
def list_clients(q: str | None = None, active: bool | None = None,
                 p: Principal = Depends(VIEW_CLIENTS),
                 c: Container = Depends(get_container)) -> list[ClientDTO]:
    return c.clients.list(p, q, active)  # type: ignore[no-any-return]


@router.post("/clients", response_model=ClientDTO, status_code=201)
def create_client(data: ClientCreate, p: Principal = Depends(MANAGE_CLIENTS),
                  c: Container = Depends(get_container)) -> ClientDTO:
    return c.clients.create(p, data)  # type: ignore[no-any-return]


@router.get("/clients/{client_id}")
def client_detail(client_id: int, p: Principal = Depends(VIEW_CLIENTS),
                  c: Container = Depends(get_container)) -> dict[str, object]:
    client = c.clients.get(p, client_id)
    detail: ClientDetail = c.students.detail(p, client, c.clients.guardians(p, client_id))
    packages = c.packages.list(p, client_id=client_id)
    return {**detail.model_dump(mode="json"),
            "packages": [pk.model_dump(mode="json") for pk in packages]}


@router.patch("/clients/{client_id}", response_model=ClientDTO)
def update_client(client_id: int, data: ClientCreate, p: Principal = Depends(MANAGE_CLIENTS),
                  c: Container = Depends(get_container)) -> ClientDTO:
    return c.clients.update(p, client_id, data)  # type: ignore[no-any-return]


@router.post("/clients/{client_id}/guardians", response_model=GuardianDTO, status_code=201)
def add_guardian(client_id: int, data: GuardianCreate, p: Principal = Depends(MANAGE_CLIENTS),
                 c: Container = Depends(get_container)) -> GuardianDTO:
    return c.clients.add_guardian(p, client_id, data)  # type: ignore[no-any-return]


@router.post("/clients/{client_id}/students", response_model=StudentDTO, status_code=201)
def add_student(client_id: int, data: StudentCreate, p: Principal = Depends(MANAGE_CLIENTS),
                c: Container = Depends(get_container)) -> StudentDTO:
    return c.students.create(p, client_id, data)  # type: ignore[no-any-return]


@router.patch("/students/{student_id}", response_model=StudentDTO)
def update_student(student_id: int, data: StudentCreate,
                   p: Principal = Depends(MANAGE_CLIENTS),
                   c: Container = Depends(get_container)) -> StudentDTO:
    return c.students.update(p, student_id, data)  # type: ignore[no-any-return]


@router.put("/students/{student_id}/consent-support", response_model=StudentDTO)
async def upload_consent(student_id: int, file: UploadFile = File(...),
                         p: Principal = Depends(MANAGE_CLIENTS),
                         c: Container = Depends(get_container)) -> StudentDTO:
    content = await file.read()
    return c.students.attach_consent_support(  # type: ignore[no-any-return]
        p, student_id, content, file.filename)


@router.get("/students/{student_id}/consent-support")
def download_consent(student_id: int,
                     p: Principal = Depends(require(Permission.DOWNLOAD_CONSENT_SUPPORT)),
                     c: Container = Depends(get_container)) -> Response:
    content, ext = c.students.consent_support(p, student_id)
    return Response(content, media_type=CONTENT_TYPES.get(ext, "application/octet-stream"),
                    headers={"Content-Disposition":
                             f'attachment; filename="autorizacion-{student_id}.{ext}"'})


# ---------------- paquetes ----------------
@router.get("/packages")
def list_packages(client_id: int | None = None, status: PackageStatus | None = None,
                  alert: bool | None = None, p: Principal = Depends(get_principal),
                  c: Container = Depends(get_container)) -> list[dict[str, object]]:
    if p.can(Permission.VIEW_PACKAGES):
        return [pk.model_dump(mode="json") for pk in c.packages.list(p, client_id, status,
                                                                      alert)]
    p.require(Permission.VIEW_ASSIGNED_PACKAGES)
    return [ref.model_dump(mode="json") for ref in c.packages.options_for_tutor(p.id)]


@router.get("/packages/alerts", response_model=list[PackageDTO])
def package_alerts(p: Principal = Depends(require(Permission.VIEW_PACKAGE_ALERTS)),
                   c: Container = Depends(get_container)) -> list[PackageDTO]:
    return c.packages.list_alerts(p)  # type: ignore[no-any-return]


@router.post("/packages", response_model=PackageDTO, status_code=201)
def create_package(data: PackageCreate, p: Principal = Depends(MANAGE_PACKAGES),
                   c: Container = Depends(get_container)) -> PackageDTO:
    return c.packages.create(p, data)  # type: ignore[no-any-return]


@router.get("/packages/{package_id}")
def package_detail(package_id: int, p: Principal = Depends(get_principal),
                   c: Container = Depends(get_container)) -> dict[str, object]:
    if p.can(Permission.VIEW_PACKAGES):
        package = c.packages.get(p, package_id)
        return {**package.model_dump(mode="json"),
                "settlements": [s.model_dump(mode="json")
                                for s in c.packages.settlements_for(p, package_id)]}
    p.require(Permission.VIEW_ASSIGNED_PACKAGES)
    ref: PackageRef = c.packages.get_for_tutor(package_id, p.id)
    return ref.model_dump(mode="json")  # sin datos del acudiente ni valores comerciales


@router.patch("/packages/{package_id}/tutors", response_model=PackageDTO)
def reassign_tutors(package_id: int, data: TutorAssignment,
                    p: Principal = Depends(MANAGE_PACKAGES),
                    c: Container = Depends(get_container)) -> PackageDTO:
    return c.packages.reassign_tutors(p, package_id, data.tutor_ids)  # type: ignore[no-any-return]


@router.post("/packages/{package_id}/mark-paid", response_model=PackageDTO)
def mark_package_paid(package_id: int, data: MarkPaidRequest,
                      p: Principal = Depends(MANAGE_PACKAGES),
                      c: Container = Depends(get_container)) -> PackageDTO:
    return c.packages.mark_paid(p, package_id, data.paid_on)  # type: ignore[no-any-return]


@router.post("/packages/{package_id}/close", response_model=PackageDTO)
def close_package(package_id: int, p: Principal = Depends(MANAGE_PACKAGES),
                  c: Container = Depends(get_container)) -> PackageDTO:
    return c.packages.close(p, package_id)  # type: ignore[no-any-return]


@router.post("/packages/{package_id}/settle-debt", response_model=SettlementDTO,
             status_code=201)
def settle_debt(package_id: int, data: SettleDebtRequest,
                p: Principal = Depends(MANAGE_PACKAGES),
                c: Container = Depends(get_container)) -> SettlementDTO:
    return c.packages.settle_debt(p, package_id, data)  # type: ignore[no-any-return]


@router.post("/debt-settlements/{settlement_id}/mark-paid", response_model=SettlementDTO)
def mark_settlement_paid(settlement_id: int, data: MarkPaidRequest,
                         p: Principal = Depends(MANAGE_PACKAGES),
                         c: Container = Depends(get_container)) -> SettlementDTO:
    return c.packages.mark_settlement_paid(  # type: ignore[no-any-return]
        p, settlement_id, data.paid_on)
