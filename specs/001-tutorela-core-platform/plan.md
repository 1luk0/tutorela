# Implementation Plan: Tutorela — Plataforma de Gestión y Liquidación Quincenal de Tutorías

**Branch**: `001-tutorela-core-platform` | **Date**: 2026-12-05 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-tutorela-core-platform/spec.md`

## Summary

Tutorela es una aplicación web responsive que gestiona usuarios internos, clientes/estudiantes con
consentimiento de datos, paquetes de horas prepagados con alertas de deuda, registro móvil de clases
con cálculo automático de honorarios, cortes quincenales con auditoría externa (checks de planeación y
feedback), cuentas de cobro en PDF con ciclo de firma y pago manual, notificaciones internas y un
dashboard financiero.

Enfoque técnico: **monolito modular orientado a objetos** en Python 3.11+ con FastAPI, SQLAlchemy 2.0
y MySQL 8. Hay ocho módulos de dominio con fronteras verificadas automáticamente. Cada módulo tiene
entidades con métodos de negocio y máquinas de estado, repositorios concretos detrás de interfaces
`ABC`, y servicios con inyección de dependencias como única puerta entre módulos. La infraestructura
(PDF con ReportLab, archivos en disco local) queda detrás de `IPdfGenerator` e `IFileStorage`. La
interfaz se renderiza en el servidor (Jinja2 + HTMX + Tailwind) dentro del mismo despliegue. Las
decisiones están justificadas en [research.md](./research.md).

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: FastAPI, SQLAlchemy 2.0 (ORM declarativo tipado), Pydantic v2 +
pydantic-settings, Alembic, PyMySQL (driver), Jinja2, HTMX (estático), Tailwind CSS (binario
standalone), ReportLab, argon2-cffi, PyJWT, APScheduler, python-multipart

**Storage**: MySQL 8.0.16+ (InnoDB, utf8mb4); sistema de archivos local (`STORAGE_ROOT`) para PDFs
generados, PDFs firmados y soportes de autorización, detrás de `IFileStorage`

**Testing**: Pytest, pytest-cov, httpx (AsyncClient), time-machine (fechas de corte), import-linter
(fronteras de módulos); MySQL real para pruebas de integración

**Target Platform**: servidor Linux (producción) / Windows 11 (desarrollo); navegadores móviles y
de escritorio actuales (Chrome, Safari iOS, Edge, Firefox)

**Project Type**: aplicación web (monolito: API REST + vistas HTML renderizadas en el servidor)

**Performance Goals**: p95 < 500 ms en pantallas y endpoints con ~30 usuarios concurrentes; generación
de una cuenta de cobro en < 3 s; pantallas < 2 s en 4G (SC-007)

**Constraints**: sin pasarelas de pago; textos en español; COP y DD/MM/AAAA; zona horaria
`America/Bogota`; mobile-first (≥ 360 px); PDF firmado ≤ 5 MB (parámetro); despliegue de una sola
instancia

**Scale/Scope**: ~30 usuarios internos (26 tutores, auxiliares y Dueña), > 60 clientes, ~2.000–4.000
clases por año, 24 cortes por año, ~15 pantallas principales

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Principio | Cómo lo cumple el diseño | Estado |
|---|-----------|--------------------------|--------|
| I | Monolito modular con fronteras estrictas | Un solo despliegue FastAPI. Módulos en `app/modules/*`, cada tabla con un único módulo dueño ([data-model §1](./data-model.md)). Entre módulos solo se importa `services.py`/`schemas.py`. `import-linter` lo verifica en CI. Grafo de dependencias acíclico (ver abajo). Los 8 dominios coinciden con la constitución v1.1.0; `CutQueryPort` aplica la inversión de dependencias que permite el Principio I. | ✅ |
| II | OOP y SOLID | Entidades con métodos de negocio y transiciones (`Session.approve()`, `TutorInvoice.reject()`); interfaces `ABC` por módulo; servicios con dependencias en `__init__`; infraestructura detrás de `IPdfGenerator`, `IFileStorage`, `IRepository`. Sin lógica en routers ni plantillas. | ✅ |
| III | Parametrización dinámica | `system_settings` append-only con vigencia por fecha; snapshots de valores en clases, paquetes y cargos extra; días de corte, plazos y fecha máx. de aprobación son parámetros. | ✅ |
| IV | Usabilidad y responsive | Jinja2 + HTMX + Tailwind mobile-first; formulario de registro de clase de una pantalla con cálculo en vivo; etiquetas de estado con color e ícono; campana global; mensajes de error en español con códigos estables. | ✅ |
| V | RBAC cerrado | Sin rutas de registro; `Role` jerárquico `OWNER ⊇ ACCOUNTANT`; `require(permission)` en cada endpoint + ownership en servicios; pruebas de API de acceso cruzado. | ✅ |
| VI | Cero procesamiento financiero | No hay integraciones de pago; solo `mark-paid` manual con fecha, usuario y audit_log. | ✅ |
| VII | Gestión pedagógica externa | Solo booleanos `planning_verified`/`feedback_verified` con autor y fecha; no existen campos ni endpoints de contenido pedagógico; `approve()` exige ambos. | ✅ |
| VIII | Ley 1581/1098 | `consent_date NOT NULL`; menor ⇒ acudiente obligatorio (entidad + servicio + `CHECK`); minimización de datos visibles para tutores; soporte en almacenamiento protegido. | ✅ |
| IX | Seguridad y calidad | Pydantic estricto, ORM parametrizado, autoescape, Argon2id, cookie HttpOnly + CSRF, rate limiting, cabeceras de seguridad, validación de PDF, audit_log; ≥ 90% de cobertura en servicios críticos ([research R-12, R-13](./research.md)). | ✅ |
| — | Alcance y formatos | Fuera de alcance respetado; es-CO, COP, DD/MM/AAAA. | ✅ |

**Resultado del gate (antes de Phase 0)**: APROBADO, sin violaciones, contra la constitución v1.1.0
(enmendada el 2026-12-05 para incluir el dominio `settings`, los puertos ABC y la verificación
automática de fronteras).

**Re-evaluación tras Phase 1**: APROBADO. El modelo de datos asigna cada tabla a un único módulo, los
contratos exponen solo operaciones de servicio y no aparecieron violaciones nuevas.

## Arquitectura

### Dependencias entre módulos (acíclicas)

```mermaid
graph TD
    auth --> users
    clients_packages --> settings
    clients_packages --> users
    clients_packages --> notifications
    sessions --> clients_packages
    sessions --> settings
    sessions --> users
    sessions --> notifications
    billing_cuts --> sessions
    billing_cuts --> users
    billing_cuts --> settings
    billing_cuts --> notifications
    dashboard --> clients_packages
    dashboard --> billing_cuts
    dashboard --> sessions
    notifications --> users
    settings --> users
```

`billing_cuts` depende de `sessions`, pero no al revés. Cuando una cuenta de cobro pasa a PAGADA,
`InvoiceService` llama a `SessionService.settle_sessions(invoice_id)`. La asignación de corte al
registrar una clase usa `CutCalendar` (utilidad pura en `app/shared`) junto con `CutQueryPort`, una
interfaz `ABC` declarada en `sessions/interfaces.py` e implementada por `billing_cuts`. Así se invierte
la dependencia sin crear un ciclo (DIP).

### Capas dentro de cada módulo

```text
router.py / views.py   → HTTP (JSON / HTML). Valida entrada con schemas, llama al servicio, sin reglas.
schemas.py             → DTOs Pydantic v2 (entrada/salida). Lo único, junto con services, importable por otros módulos.
services.py            → Casos de uso. Dependencias por __init__ (repos propios, servicios ajenos, puertos ABC).
models.py              → Entidades ORM con métodos de negocio y transiciones de estado.
interfaces.py          → Contratos ABC del módulo (repositorios, puertos).
repositories.py        → Implementaciones SQLAlchemy de las interfaces.
```

### Servicios principales y clases clave

| Módulo | Clases |
|--------|--------|
| `core` | `Settings` (config), `Database`/`UnitOfWork`, `Container` (composición), `Role`, `Permission`, `require()`, `JwtService`, `PasswordHasher`, `CsrfMiddleware`, `DomainError` (+ `InvalidStateTransition`, `BusinessRuleViolation`, `PermissionDenied`, `NotFound`, `StaleVersion`), `AuditLogger` |
| `shared` | `IRepository[T]`, `IPdfGenerator`, `IFileStorage`, `CutCalendar`, `CutPeriod`, `Money` (helpers Decimal/COP), `ReportLabPdfGenerator`, `LocalFileStorage`, `PdfUploadValidator` |
| `auth` | `AuthService` (login, logout, cambio de contraseña), `LoginRateLimiter` |
| `users` | `User`, `UserService`, `IUserRepository` |
| `settings` | `SystemSetting`, `SettingsService.get(key, at)`, `SettingsService.change(key, value, by, reason)`, `SettingKey` (enum) |
| `clients_packages` | `Client`, `Guardian`, `Student`, `HourPackage` (`consume`, `restore`, `settle_debt`, `mark_paid`), `DebtSettlement`, `ClientService`, `StudentService`, `PackageService` |
| `sessions` | `Session` (`register`, `edit`, `set_check`, `approve`, `defer`, `settle`, `delete`), `FeeCalculator`, `SessionService`, `CutQueryPort` |
| `billing_cuts` | `PayCut`, `CutTutorApproval`, `TutorInvoice` (`upload_signed`, `reject`, `accept`, `mark_paid`), `SignedFile`, `CutService` (aprobación, cierre, catch-up), `InvoiceService`, `InvoiceNumberSequence`, `InvoicePdfBuilder` |
| `notifications` | `Notification`, `NotificationService.notify(...)`, `NotificationService.unread_count(...)` |
| `dashboard` | `DashboardService` (solo agrega datos de otros servicios; sin tablas) |
| `jobs` (en `app/`) | `RegistrationReminderJob`, `ApprovalDeadlineJob`, `Scheduler` (APScheduler) |

### Flujos críticos (transacción única por caso de uso)

1. **Registrar clase**: `SessionService.register()` → `PackageService.get_for_tutor()` (verifica
   asignación) → `SettingsService` (snapshot) → `FeeCalculator` → `CutQueryPort.cut_for(fecha, hoy)` →
   `PackageService.consume(package_id, minutos)` (`FOR UPDATE`, activa alerta) → guarda la clase. Si se
   activa la alerta, `NotificationService` avisa a la Dueña.
2. **Aprobar corte de tutor**: `CutService.approve_tutor()` → valida fecha máxima → obtiene
   `SessionService.list_for_cut()` → `SessionService.approve_and_defer()` → si hay aprobadas,
   `InvoiceService.generate()` (consecutivo `FOR UPDATE`, `InvoicePdfBuilder` → `IPdfGenerator` →
   `IFileStorage`) → `CutTutorApproval` → notificación.
3. **Cerrar corte vencido** (job / catch-up): `CutService.close_expired()` → difiere las clases no
   aprobadas al siguiente corte → `closed_at`.
4. **Pagar cuenta**: `InvoiceService.mark_paid()` (solo OWNER) → `SessionService.settle_sessions()` →
   audit_log → notificación.

## Project Structure

### Documentation (this feature)

```text
specs/001-tutorela-core-platform/
├── plan.md              # Este archivo
├── research.md          # Phase 0: decisiones técnicas
├── data-model.md        # Phase 1: tablas, restricciones, máquinas de estado
├── quickstart.md        # Phase 1: puesta en marcha y validación E2E
├── contracts/
│   └── rest-api.md      # Phase 1: endpoints REST y páginas HTML
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
app/
├── main.py                     # crea FastAPI, monta routers/vistas, middlewares, scheduler
├── cli.py                      # create-owner, run-daily-jobs
├── core/
│   ├── config.py               # Settings (pydantic-settings)
│   ├── database.py             # engine, SessionLocal, Base, UnitOfWork
│   ├── container.py            # composición de servicios por request
│   ├── exceptions.py           # DomainError y derivados + handlers HTTP (mensajes en español)
│   ├── audit.py                # AuditLog (modelo) + AuditLogger
│   └── security/
│       ├── rbac.py             # Role, Permission, ROLE_PERMISSIONS, require()
│       ├── jwt.py              # JwtService
│       ├── passwords.py        # PasswordHasher (Argon2id)
│       ├── csrf.py             # CsrfMiddleware
│       └── headers.py          # SecurityHeadersMiddleware
├── shared/
│   ├── interfaces.py           # IRepository, IPdfGenerator, IFileStorage
│   ├── cut_calendar.py         # CutCalendar, CutPeriod
│   ├── money.py
│   ├── pdf/reportlab_generator.py
│   └── storage/local_storage.py, upload_validator.py
├── modules/
│   ├── auth/        {router, views, schemas, services, rate_limiter}.py
│   ├── users/       {models, interfaces, repositories, services, schemas, router, views}.py
│   ├── settings/    {models, interfaces, repositories, services, schemas, router, views}.py
│   ├── clients_packages/ {models, interfaces, repositories, services, schemas, router, views}.py
│   ├── sessions/    {models, interfaces, repositories, services, fee_calculator, schemas, router, views}.py
│   ├── billing_cuts/{models, interfaces, repositories, services, invoice_pdf, schemas, router, views}.py
│   ├── notifications/{models, interfaces, repositories, services, schemas, router, views}.py
│   └── dashboard/   {services, schemas, router, views}.py
├── jobs/
│   ├── scheduler.py
│   ├── registration_reminder.py
│   └── approval_deadline.py
├── templates/
│   ├── base.html, components/ (status_badge, bell, alerts, form_field, money)
│   └── <módulo>/*.html
└── static/
    ├── css/ (tailwind input/output), js/htmx.min.js
    └── img/

migrations/                     # Alembic (env.py, versions/)
tests/
├── conftest.py
├── fakes/                      # repositorios en memoria, FakePdfGenerator, InMemoryFileStorage, FakeClock
├── unit/                       # dominio, FeeCalculator, CutCalendar, RBAC, servicios con fakes
├── integration/                # repos + servicios contra MySQL de prueba
├── api/                        # httpx: permisos, validaciones, flujos por historia
└── architecture/               # contratos import-linter
pyproject.toml                  # dependencias, ruff, mypy, pytest, import-linter
alembic.ini
.env.example
tailwind.config.js
```

**Structure Decision**: es un proyecto único en la raíz, con el paquete `app/` organizado como
monolito modular. Backend y frontend van en el mismo despliegue: las vistas Jinja2 viven junto al
módulo que las sirve. Los directorios reales son los del árbol anterior.

## Estrategia de pruebas

| Nivel | Objetivo | Herramientas | Casos clave |
|-------|----------|--------------|-------------|
| Unitarias de dominio | Entidades y máquinas de estado | pytest | Transiciones válidas e inválidas de `Session` y `TutorInvoice`; `HourPackage.consume()` a 0 y negativo activa la alerta; `settle_debt()` en ambos métodos; `Student` menor sin acudiente. |
| Unitarias de cálculo | `FeeCalculator`, `CutCalendar` | pytest parametrizado, time-machine | Ejemplos de la especificación ($78.000, $45.000, tope $10.000); febrero normal y bisiesto, 31 de diciembre, registro el día 14 frente al 15. |
| Unitarias de servicio | Reglas con dependencias falsas | fakes en `tests/fakes` | `SessionService` (asignación de corte, plazo, corrección con motivo), `CutService` (fecha máxima, aprobación doble, aplazamiento), `InvoiceService` (consecutivo, rechazo, solo OWNER paga), `SettingsService` (vigencia por fecha), RBAC (herencia OWNER ⊇ ACCOUNTANT). |
| Integración | Persistencia real | MySQL de prueba, Alembic, rollback por prueba | `FOR UPDATE` del saldo con dos registros concurrentes; unicidad de consecutivo; `CHECK` constraints; historial de parámetros. |
| API | Contrato HTTP y seguridad | httpx AsyncClient | 401/403 por rol; acceso cruzado entre tutores; 409 por versión desactualizada; 415/413 en cargas; CSRF ausente → 403. |
| Arquitectura | Fronteras de módulos | import-linter | Ningún módulo importa `models`/`repositories` de otro; `core`/`shared` no importan módulos. |
| E2E manual | Historias completas | [quickstart.md](./quickstart.md) V1–V14 | Validación en celular (375 px) y escritorio. |

Umbral: cobertura ≥ 90% en `services.py` de `sessions`, `clients_packages`, `billing_cuts`, `settings`
y en `core/security`. La suite completa debe pasar antes de integrar cualquier cambio.

## Complexity Tracking

Sin violaciones de la constitución v1.1.0. Decisiones que antes figuraban aquí y ya quedaron
alineadas:

- Dominio `settings`: incorporado al Principio I en la enmienda 1.1.0.
- `CutQueryPort` (`sessions` declara el puerto, `billing_cuts` lo implementa): inversión de
  dependencias permitida explícitamente por el Principio I (v1.1.0).
- Estado `APROBADA_PAGO`: forma parte de la especificación (Glosario de estados y FR-036).
