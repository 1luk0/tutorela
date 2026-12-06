"""Contrato del repositorio de parámetros (solo agrega, nunca modifica)."""

from abc import ABC, abstractmethod
from datetime import datetime

from app.modules.settings.models import SystemSetting


class ISettingRepository(ABC):
    @abstractmethod
    def append(self, setting: SystemSetting) -> SystemSetting: ...

    @abstractmethod
    def current(self, key: str, at: datetime) -> SystemSetting | None: ...

    @abstractmethod
    def history(self, key: str) -> list[SystemSetting]:
        """Versiones de la clave, de la más reciente a la más antigua."""
