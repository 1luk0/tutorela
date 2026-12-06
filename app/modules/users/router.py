"""API de usuarios (/api/v1/users). No existe ruta de auto-registro (Principio V)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.container import Container, get_container
from app.core.security.rbac import Permission, Principal, Role, require
from app.modules.users.schemas import UserCreate, UserCreated, UserDTO, UserUpdate

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.get("", response_model=list[UserDTO])
def list_users(role: Role | None = None, active: bool | None = None, q: str | None = None,
               p: Principal = Depends(require(Permission.VIEW_USERS)),
               c: Container = Depends(get_container)) -> list[UserDTO]:
    return c.users.list(p, role, active, q)  # type: ignore[no-any-return]


@router.post("", response_model=UserCreated, status_code=201)
def create_user(data: UserCreate, p: Principal = Depends(require(Permission.MANAGE_USERS)),
                c: Container = Depends(get_container)) -> UserCreated:
    return c.users.create(p, data)  # type: ignore[no-any-return]


@router.get("/{user_id}", response_model=UserDTO)
def get_user(user_id: int, p: Principal = Depends(require(Permission.VIEW_USERS)),
             c: Container = Depends(get_container)) -> UserDTO:
    return c.users.get_visible(p, user_id)  # type: ignore[no-any-return]


@router.patch("/{user_id}", response_model=UserDTO)
def update_user(user_id: int, data: UserUpdate,
                p: Principal = Depends(require(Permission.MANAGE_USERS)),
                c: Container = Depends(get_container)) -> UserDTO:
    return c.users.update_contact(p, user_id, data)  # type: ignore[no-any-return]


@router.post("/{user_id}/deactivate", response_model=UserDTO)
def deactivate(user_id: int, p: Principal = Depends(require(Permission.MANAGE_USERS)),
               c: Container = Depends(get_container)) -> UserDTO:
    return c.users.deactivate(p, user_id)  # type: ignore[no-any-return]


@router.post("/{user_id}/activate", response_model=UserDTO)
def activate(user_id: int, p: Principal = Depends(require(Permission.MANAGE_USERS)),
             c: Container = Depends(get_container)) -> UserDTO:
    return c.users.activate(p, user_id)  # type: ignore[no-any-return]


@router.post("/{user_id}/reset-password")
def reset_password(user_id: int, p: Principal = Depends(require(Permission.MANAGE_USERS)),
                   c: Container = Depends(get_container)) -> dict[str, str]:
    return {"temporary_password": c.users.reset_password(p, user_id)}
