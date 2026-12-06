"""Repositorio SQLAlchemy de parámetros: sin UPDATE ni DELETE (FR-010)."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.settings.interfaces import ISettingRepository
from app.modules.settings.models import SystemSetting


class SqlSettingRepository(ISettingRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def append(self, setting: SystemSetting) -> SystemSetting:
        self._s.add(setting)
        self._s.flush()
        return setting

    def current(self, key: str, at: datetime) -> SystemSetting | None:
        stmt = (select(SystemSetting)
                .where(SystemSetting.setting_key == key, SystemSetting.valid_from <= at)
                .order_by(SystemSetting.valid_from.desc()).limit(1))
        return self._s.scalar(stmt)

    def history(self, key: str) -> list[SystemSetting]:
        stmt = (select(SystemSetting).where(SystemSetting.setting_key == key)
                .order_by(SystemSetting.valid_from.desc()))
        return list(self._s.scalars(stmt))
