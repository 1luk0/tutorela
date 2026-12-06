"""API de parámetros (/api/v1/settings)."""

from datetime import datetime

from fastapi import APIRouter, Depends

from app.core.container import Container, get_container
from app.core.exceptions import NotFound
from app.core.security.rbac import Permission, Principal, require
from app.modules.settings.models import SettingKey
from app.modules.settings.schemas import SettingChange, SettingVersion, SettingView

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])


def _key(key: str) -> SettingKey:
    try:
        return SettingKey(key)
    except ValueError:
        raise NotFound("El parámetro no existe.")


@router.get("", response_model=list[SettingView])
def list_current(p: Principal = Depends(require(Permission.VIEW_SETTINGS)),
                 c: Container = Depends(get_container)) -> list[SettingView]:
    return c.settings.list_current(p)  # type: ignore[no-any-return]


@router.get("/{key}/history", response_model=list[SettingVersion])
def history(key: str, p: Principal = Depends(require(Permission.VIEW_SETTINGS_HISTORY)),
            c: Container = Depends(get_container)) -> list[SettingVersion]:
    return c.settings.history(p, _key(key))  # type: ignore[no-any-return]


@router.get("/{key}")
def value_at(key: str, at: datetime | None = None,
             p: Principal = Depends(require(Permission.VIEW_SETTINGS)),
             c: Container = Depends(get_container)) -> dict[str, object]:
    k = _key(key)
    value = c.settings.get(k, at)
    return {"key": k.value, "value": value if not hasattr(value, "quantize") else str(value),
            "at": at}


@router.post("/{key}", response_model=SettingView, status_code=201)
def change(key: str, data: SettingChange,
           p: Principal = Depends(require(Permission.MANAGE_SETTINGS)),
           c: Container = Depends(get_container)) -> SettingView:
    return c.settings.change(p, _key(key), data.value, data.valid_from,  # type: ignore[no-any-return]
                             data.reason)
