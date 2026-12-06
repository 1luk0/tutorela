# Tutorela

Plataforma web responsive para la operación de una empresa de tutorías personalizadas: usuarios y
roles, clientes y estudiantes (con autorización de datos según las leyes 1581 de 2012 y 1098 de
2006), paquetes de horas prepagados con alertas de deuda, registro de clases con cálculo automático
de honorarios, cortes quincenales con auditoría externa, cuentas de cobro en PDF con firma y
desembolso, notificaciones internas y un dashboard financiero para la Dueña.

Tutorela no procesa pagos: los ingresos y desembolsos se hacen por bancos externos y aquí solo se
marcan. Tampoco guarda planeaciones ni feedback; solo registra que se verificaron.

- Especificación: [specs/001-tutorela-core-platform/spec.md](specs/001-tutorela-core-platform/spec.md)
- Plan técnico: [plan.md](specs/001-tutorela-core-platform/plan.md) ·
  Modelo de datos: [data-model.md](specs/001-tutorela-core-platform/data-model.md) ·
  API: [contracts/rest-api.md](specs/001-tutorela-core-platform/contracts/rest-api.md)

## Requisitos

- Python 3.11 o superior (desarrollado con 3.12)
- MySQL 8.0.16 o superior (InnoDB, utf8mb4)
- Opcional: binario standalone de Tailwind CSS v3, solo si cambia los estilos

## Arranque rápido

La guía completa, con los escenarios de validación V1–V14, está en
[quickstart.md](specs/001-tutorela-core-platform/quickstart.md).

```bash
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1 · Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env              # SECRET_KEY y DB_HOST/DB_USER/DB_PASSWORD/DB_NAME
python -m alembic upgrade head              # crea las tablas y siembra los parámetros iniciales
python -m app.cli create-owner --email duena@example.com --name "Dueña" --document 1000000000
python -m uvicorn app.main:create_app --factory --reload
```

> **Windows:** los comandos usan `python -m …` porque Smart App Control / Control de
> aplicaciones puede bloquear los lanzadores `.exe` de `.venv\Scripts` (`uvicorn.exe`,
> `pytest.exe`, `alembic.exe`…). Si `Activate.ps1` también falla, use la ruta completa:
> `.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload`.

Luego abra `http://localhost:8000/login`. Al arrancar, la app corre los trabajos diarios pendientes
(cierre de aprobaciones y recordatorios de registro) y los programa a las 00:05 y 07:00, hora de
Bogotá. También se pueden correr a mano con `python -m app.cli run-daily-jobs`.

Para ver la app con contenido: `python -m app.cli seed-demo` crea un auxiliar, 4 tutores, clientes,
paquetes, clases y cuentas de cobro en distintos estados (contraseña de las cuentas demo: `Demo12345!`).

Si la Dueña olvida su contraseña: `python -m app.cli reset-password --email duena@example.com`
(la pide dos veces). Las cuentas de tutores y auxiliares se restablecen desde **Usuarios**.

Para recompilar los estilos después de cambiar plantillas:

```bash
tailwindcss -i app/static/css/input.css -o app/static/css/output.css --minify
```

## Arquitectura

Es un monolito modular orientado a objetos, hecho con FastAPI, SQLAlchemy 2, Pydantic v2, Jinja2,
HTMX y Tailwind.

```
app/
  core/        configuración, BD, contenedor de dependencias, seguridad (JWT en cookie, RBAC,
               CSRF, cabeceras), excepciones de dominio, logging JSON sin datos personales
  shared/      abstracciones de infraestructura (IFileStorage, IPdfGenerator, IRepository),
               fechas de corte, dinero en COP
  modules/
    auth/              inicio de sesión, cambio de contraseña, bloqueo por intentos
    users/             Dueña, Auxiliar Contable y Tutores
    settings/          parámetros con historial (tarifas, transporte, topes, días de corte)
    clients_packages/  clientes, acudientes, estudiantes, paquetes de horas y saldos de deuda
    sessions/          registro de clases, cálculo de honorarios, checks de auditoría
    billing_cuts/      cortes quincenales, aprobación, cuentas de cobro (PDF), firmas y pagos
    notifications/     campana interna y avisos manuales
    dashboard/         indicadores financieros de la Dueña
  jobs/        trabajos diarios (APScheduler) idempotentes
  templates/   páginas Jinja2 + fragmentos HTMX (sin JavaScript en línea; CSP estricta)
migrations/    Alembic 0001–0005
```

Cada módulo tiene `models.py` (entidades con sus reglas y transiciones de estado), `interfaces.py`,
`repositories.py`, `services.py`, `schemas.py`, `router.py` (API JSON en `/api/v1`) y `views.py`
(páginas HTML). Un módulo solo puede usar los `services`, `schemas` o `interfaces` de otro.
`import-linter` y una prueba de arquitectura lo verifican.

## Pruebas y calidad

```bash
python -m pytest                              # todo (las pruebas de concurrencia en MySQL se omiten sin BD)
python -m pytest tests/unit                   # dominio y servicios con repositorios en memoria
python -m pytest tests/api                    # flujos HTTP, permisos, CSRF y renderizado de cada página
python -m pytest tests/integration            # restricciones de BD; concurrencia solo con MySQL
python -m pytest --cov=app --cov-report=term-missing
python -m ruff check .
python -m mypy app
python -c "import sys; from importlinter.cli import lint_imports_command; sys.exit(lint_imports_command())"   # fronteras entre módulos
```

Para correr las pruebas contra MySQL, ponga `DB_TEST_NAME` en el `.env` (o `TEST_DATABASE_URL`), con una base
vacía (por ejemplo `tutorela_test`). Las pruebas crean el esquema con las migraciones de Alembic.
