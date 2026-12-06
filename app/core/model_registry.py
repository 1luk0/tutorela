"""Importa los modelos de todos los módulos para registrar sus tablas en Base.metadata.

Lo usan Alembic y las pruebas. No contiene lógica de negocio.
"""

import importlib

MODEL_MODULES = (
    "app.core.audit",
    "app.modules.users.models",
    "app.modules.settings.models",
    "app.modules.notifications.models",
    "app.modules.clients_packages.models",
    "app.modules.sessions.models",
    "app.modules.billing_cuts.models",
)


def import_all_models() -> None:
    for name in MODEL_MODULES:
        importlib.import_module(name)
