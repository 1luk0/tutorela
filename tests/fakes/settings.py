from datetime import datetime

from app.modules.settings.interfaces import ISettingRepository
from app.modules.settings.models import SettingKey, SystemSetting

DEFAULT_VALUES: dict[SettingKey, object] = {
    SettingKey.TUTOR_RATE_INDIVIDUAL: "30000.00",
    SettingKey.TUTOR_RATE_GROUP: "35000.00",
    SettingKey.TRANSPORT_ALLOWANCE: "10000.00",
    SettingKey.MATERIALS_CAP_PER_HOUR: "5000.00",
    SettingKey.CLIENT_RATE_INDIVIDUAL: "60000.00",
    SettingKey.CLIENT_RATE_GROUP: "45000.00",
    SettingKey.EXTRA_HOUR_PRICE: "40000.00",
    SettingKey.CUT_DAYS: [15, 30],
    SettingKey.REGISTRATION_OFFSET_DAYS: 1,
    SettingKey.APPROVAL_DEADLINE_OFFSET_DAYS: 0,
    SettingKey.MAX_UPLOAD_MB: 5,
    SettingKey.OPENING_CASH: "0.00",
}


class InMemorySettingRepository(ISettingRepository):
    def __init__(self) -> None:
        self.rows: list[SystemSetting] = []

    def append(self, setting: SystemSetting) -> SystemSetting:
        setting.id = len(self.rows) + 1
        self.rows.append(setting)
        return setting

    def current(self, key: str, at: datetime) -> SystemSetting | None:
        rows = [r for r in self.rows if r.setting_key == key and r.valid_from <= at]
        return max(rows, key=lambda r: r.valid_from) if rows else None

    def history(self, key: str) -> list[SystemSetting]:
        return sorted((r for r in self.rows if r.setting_key == key),
                      key=lambda r: r.valid_from, reverse=True)


def seed_settings(repo: ISettingRepository, valid_from: datetime,
                  overrides: dict[SettingKey, object] | None = None) -> None:
    values = {**DEFAULT_VALUES, **(overrides or {})}
    for key, value in values.items():
        repo.append(SystemSetting(setting_key=key.value, value=value, valid_from=valid_from,
                                  changed_by=1))
