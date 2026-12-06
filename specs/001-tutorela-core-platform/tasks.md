---

description: "Lista de tareas de implementación de Tutorela (monolito modular OOP)"
---

# Tasks: Tutorela — Plataforma de Gestión y Liquidación Quincenal de Tutorías

**Input**: Documentos de diseño en `specs/001-tutorela-core-platform/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md),
[data-model.md](./data-model.md), [contracts/rest-api.md](./contracts/rest-api.md), [quickstart.md](./quickstart.md)

**Tests**: SE INCLUYEN. El Principio IX de la constitución exige pruebas unitarias automatizadas sobre
las clases de servicio críticas, y el plan fija una cobertura ≥ 90% en ellas. Las pruebas de cada
historia se escriben primero y deben fallar antes de implementar.

**Organization**: tareas agrupadas por historia de usuario; cada historia es un incremento verificable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: se puede hacer en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: historia de usuario de la especificación (US1…US7)
- Rutas relativas a la raíz del repositorio, según la estructura de [plan.md](./plan.md)
- Las citas `data-model.md Entidad.campo` remiten a la definición canónica de tipo y restricciones

## Orden de las historias

Por prioridad, US2 (P1) va antes que US3 (P2), pero registrar una clase necesita un paquete asignado.
Por eso el orden de ejecución es: **US1 → US3 → US2 → US4 → US6 → US5 → US7**. El MVP operativo es
US1 + US3 + US2.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: inicializar el proyecto, las herramientas y el esqueleto modular

- [X] T001 Crear el esqueleto de carpetas de [plan.md](./plan.md) (`app/core/security`, `app/shared/pdf`, `app/shared/storage`, `app/modules/{auth,users,settings,clients_packages,sessions,billing_cuts,notifications,dashboard}`, `app/jobs`, `app/templates/components`, `app/static/{css,js,img}`, `migrations/`, `tests/{fakes,unit,integration,api,architecture}`) con `__init__.py` en cada paquete Python
- [X] T002 Crear `pyproject.toml` con Python ≥ 3.11 y las dependencias de [plan.md](./plan.md) Technical Context (fastapi, uvicorn[standard], sqlalchemy>=2.0, pymysql, cryptography, alembic, pydantic>=2, pydantic-settings, jinja2, python-multipart, reportlab, argon2-cffi, pyjwt, apscheduler, tzdata) y las de desarrollo (pytest, pytest-cov, pytest-asyncio, httpx, time-machine, import-linter, ruff, mypy); generar `requirements.txt` y `requirements-dev.txt`
- [X] T003 [P] Configurar ruff (lint + formato), mypy estricto sobre `app/` y pytest (`testpaths`, marcadores `unit`, `integration`, `api`) en `pyproject.toml`
- [X] T004 [P] Crear `.env.example` (DATABASE_URL, TEST_DATABASE_URL, SECRET_KEY, STORAGE_ROOT, ENVIRONMENT, TIMEZONE=America/Bogota, ACCESS_TOKEN_HOURS=8) y `.gitignore` (.env, .venv, storage/, __pycache__, app/static/css/output.css)
- [X] T005 [P] Configurar Tailwind con el binario standalone: `tailwind.config.js` (contenido `app/templates/**/*.html`), `app/static/css/input.css` y descargar `app/static/js/htmx.min.js`
- [X] T006 [P] Inicializar Alembic: `alembic.ini` y `migrations/env.py` leyendo DATABASE_URL de la configuración e importando los modelos de todos los módulos para autogenerar
- [X] T007 [P] Configurar en `pyproject.toml` los contratos de import-linter (independencia: ningún `app.modules.X` importa `app.modules.Y.models` ni `app.modules.Y.repositories`; capas: `app.core` y `app.shared` no importan `app.modules`) y crear `tests/architecture/test_module_boundaries.py`, que ejecuta `lint-imports`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: núcleo técnico y módulos transversales que usan todas las historias

**⚠️ CRITICAL**: ninguna historia puede empezar antes de terminar esta fase

### Núcleo (`app/core`, `app/shared`)

- [X] T008 Implementar `Settings` con pydantic-settings en `app/core/config.py` (variables de T004; `docs_enabled` solo si ENVIRONMENT=development)
- [X] T009 Implementar `Base` declarativa (con convención de nombres de constraints y mixin `created_at`/`updated_at` en `DATETIME(6)` UTC), engine MySQL `utf8mb4`, `SessionLocal` y `UnitOfWork` (commit al terminar el request, rollback ante error) en `app/core/database.py`
- [X] T010 [P] Implementar la jerarquía `DomainError` → `BusinessRuleViolation`, `InvalidStateTransition`, `PermissionDenied`, `NotFound`, `StaleVersion`, `FileRejected` (con `code` estable y mensaje en español) y sus handlers HTTP con el formato de error y los códigos 400/403/404/409/413/415/422 de [contracts/rest-api.md](./contracts/rest-api.md) en `app/core/exceptions.py`
- [X] T011 [P] Implementar `Role` (OWNER, ACCOUNTANT, TUTOR), `Permission` y `ROLE_PERMISSIONS`, con OWNER = ACCOUNTANT ∪ permisos propios, más la dependencia FastAPI `require(permission)` en `app/core/security/rbac.py`
- [X] T012 [P] Implementar `PasswordHasher` (Argon2id: hash, verify, needs_rehash) en `app/core/security/passwords.py`
- [X] T013 [P] Implementar `JwtService` (HS256, claims `sub`, `role`, `ver`, expiración configurable; emitir y validar) en `app/core/security/jwt.py`
- [X] T014 [P] Implementar `CsrfMiddleware` (cookie `tutorela_csrf` + cabecera `X-CSRF-Token` o campo oculto `csrf_token`; aplica a POST/PUT/PATCH/DELETE; responde 403 si falta) en `app/core/security/csrf.py`
- [X] T015 [P] Implementar `SecurityHeadersMiddleware` (CSP, X-Content-Type-Options, X-Frame-Options DENY, Referrer-Policy y HSTS fuera de desarrollo) en `app/core/security/headers.py`
- [X] T016 Implementar el modelo `AuditLog` según data-model.md §3.16 (`AuditLog.actor_id`, `AuditLog.action`, `AuditLog.entity_type`, `AuditLog.entity_id`, `AuditLog.before_data`, `AuditLog.after_data`, `AuditLog.reason`, `AuditLog.ip_address`, índices `ix_audit_entity` e `ix_audit_actor`) y `AuditLogger.record(...)`, que solo agrega filas, en `app/core/audit.py`
- [X] T017 [P] Definir las interfaces `IRepository[T]` (get, add, list), `IPdfGenerator` (`render(document) -> bytes`) e `IFileStorage` (`save(bytes, folder) -> path`, `open(path) -> bytes`, `delete(path)`) como `ABC` en `app/shared/interfaces.py`
- [X] T018 [P] Implementar los helpers `Money` (Decimal, quantize 0.01 ROUND_HALF_UP, formato COP sin decimales `$78.000`) y de fechas (formato DD/MM/AAAA, conversión UTC ↔ America/Bogota) en `app/shared/money.py` y `app/shared/dates.py`
- [X] T019 [P] Escribir pruebas unitarias de `CutCalendar` en `tests/unit/test_cut_calendar.py`: periodos 1–15 y 16–fin de mes, corte en febrero normal (28) y bisiesto (29), 31 de diciembre → corte del 15 de enero siguiente, plazo de registro (día 14 frente a 15), fecha máxima de aprobación con desplazamiento 0 y 2, días de corte personalizados
- [X] T020 Implementar `CutCalendar` y `CutPeriod` (utilidad pura parametrizada por `cut_days`, `registration_offset_days` y `approval_deadline_offset_days`, según research.md R-09) en `app/shared/cut_calendar.py` hasta que pase T019
- [X] T021 [P] Implementar `LocalFileStorage(IFileStorage)` (raíz STORAGE_ROOT, nombres UUID, impide path traversal) en `app/shared/storage/local_storage.py`
- [X] T022 [P] Implementar `PdfUploadValidator` (extensión, MIME, firma `%PDF-` y tamaño máximo recibido como argumento; lanza `FileRejected` con 413/415) en `app/shared/storage/upload_validator.py`
- [X] T023 [P] Implementar `ReportLabPdfGenerator(IPdfGenerator)` (Platypus: encabezado, tabla, totales) en `app/shared/pdf/reportlab_generator.py`
- [X] T024 [P] Crear los fakes de pruebas en `tests/fakes/`: `InMemoryFileStorage`, `FakePdfGenerator`, `FakeClock` y una base `InMemoryRepository`
- [X] T025 Crear `tests/conftest.py` con fixtures: settings de prueba, motor MySQL de prueba (`TEST_DATABASE_URL`) con `alembic upgrade head` una vez por sesión y una transacción con rollback por prueba, `AsyncClient` de httpx, y fábricas de usuarios autenticados por rol (cookie + CSRF)

### Módulo `users` (base de la autenticación)

- [X] T026 Implementar la entidad `User` según data-model.md §3.1 (`User.role`, `User.full_name`, `User.document_number` único, `User.email` único y normalizado a minúsculas, `User.phone`, `User.password_hash`, `User.credentials_version`, `User.must_change_password`, `User.is_active`, `User.last_login_at`, índice `ix_users_role_active`) con los métodos `deactivate()`, `activate()` y `bump_credentials()` en `app/modules/users/models.py`
- [X] T027 Definir `IUserRepository` (get, get_by_email, get_by_document, list(role, active, q), add) en `app/modules/users/interfaces.py` e implementarla con SQLAlchemy en `app/modules/users/repositories.py`

### Módulo `auth`

- [X] T028 [P] Escribir pruebas unitarias de `AuthService` y `LoginRateLimiter` en `tests/unit/auth/test_auth_service.py`: login correcto, credenciales inválidas con mensaje genérico, usuario inactivo rechazado, bloqueo tras 5 fallos en 15 minutos, token invalidado al cambiar `User.credentials_version`, cambio de contraseña con mínimo de 10 caracteres
- [X] T029 Implementar `LoginRateLimiter` (en memoria, por email + IP) en `app/modules/auth/rate_limiter.py` y `AuthService` (login, logout, `get_current_user` que valida `ver` e `is_active`, change_password) en `app/modules/auth/services.py`
- [X] T030 Implementar las dependencias `get_current_user` y `get_uow`, y el contenedor de composición `Container` (arma los servicios de cada request compartiendo la misma `UnitOfWork`) en `app/core/container.py`
- [X] T031 Implementar los schemas y endpoints `/api/v1/auth/login`, `/logout`, `/me` y `/change-password` de [contracts/rest-api.md](./contracts/rest-api.md) (cookies HttpOnly, Secure, SameSite=Lax) en `app/modules/auth/schemas.py` y `app/modules/auth/router.py`
- [X] T032 Implementar `views.py` del módulo `auth` con la página `/login` y la redirección de `/` según rol, y la plantilla `app/templates/auth/login.html` (mobile-first, errores en español)

### Módulo `settings` (parámetros con historial)

- [X] T033 [P] Escribir pruebas unitarias de `SettingsService` en `tests/unit/settings/test_settings_service.py`: valor vigente en una fecha, un cambio crea una versión nueva sin modificar la anterior, historial ordenado, validación de tipo por clave (decimal > 0, lista de días 1–31, enteros ≥ 0), solo OWNER puede cambiar
- [X] T034 Implementar `SettingKey` (enum con las 11 claves de data-model.md §3.2) y la entidad `SystemSetting` según data-model.md §3.2 (`SystemSetting.setting_key`, `SystemSetting.value`, `SystemSetting.valid_from`, `SystemSetting.changed_by`, `SystemSetting.reason`, `UNIQUE uq_setting_key_valid_from`) en `app/modules/settings/models.py`
- [X] T035 Definir `ISettingRepository` (append, current(key, at), history(key)) en `app/modules/settings/interfaces.py` e implementarla sin UPDATE ni DELETE en `app/modules/settings/repositories.py`
- [X] T036 Implementar `SettingsService` (`get(key, at=None)`, `get_all_current()`, `change(key, value, by, valid_from, reason)` con audit_log, `history(key)`) en `app/modules/settings/services.py` hasta que pase T033
- [X] T037 Implementar los schemas y endpoints `/api/v1/settings` (GET vigentes, GET `/{key}/history`, GET `/{key}?at=`, POST `/{key}`) en `app/modules/settings/schemas.py` y `app/modules/settings/router.py`, más la página `/configuracion` (formulario por parámetro con historial desplegable) en `app/modules/settings/views.py` y `app/templates/settings/index.html`

### Módulo `notifications` (núcleo de envío)

- [X] T038 Implementar la entidad `Notification` según data-model.md §3.15 (`Notification.recipient_id`, `Notification.type` con los 7 valores del enum, `Notification.title`, `Notification.message`, `Notification.link_path`, `Notification.is_read`, `Notification.read_at`, `Notification.created_by`, índice `ix_notif_recipient`) con el método `mark_read()` en `app/modules/notifications/models.py`
- [X] T039 Definir `INotificationRepository` en `app/modules/notifications/interfaces.py`, implementarla en `app/modules/notifications/repositories.py` e implementar `NotificationService.notify(recipient_ids, type, title, message, link_path, created_by)` y `notify_role(role, ...)` en `app/modules/notifications/services.py`

### Cortes quincenales (base para asignar clases a un corte)

- [X] T040 Implementar la entidad `PayCut` según data-model.md §3.10 (`PayCut.period_start` único, `PayCut.period_end`, `PayCut.cut_date`, `PayCut.registration_deadline`, `PayCut.approval_deadline`, `PayCut.status`, `PayCut.reminder_sent_at`, `PayCut.closed_at`) con los métodos `is_registration_open(now)`, `is_approval_open(now)` y `close(now)` en `app/modules/billing_cuts/models.py`
- [X] T041 Definir `IPayCutRepository` (by_date, current_open, next_after, add) en `app/modules/billing_cuts/interfaces.py` e implementarla en `app/modules/billing_cuts/repositories.py`
- [X] T042 Declarar el puerto `CutQueryPort` (`cut_for_registration(session_date, now) -> CutRef`, `get(cut_id) -> CutRef`, `next_cut(cut_id) -> CutRef`) como `ABC` en `app/modules/sessions/interfaces.py`, junto con el DTO `CutRef` en `app/modules/sessions/schemas.py`
- [X] T043 Implementar `CutService.ensure_cuts(now)`, que crea el corte actual y el siguiente con `CutCalendar` y los parámetros vigentes de `SettingsService`, y `CutQueryAdapter(CutQueryPort)` (si ya pasó el plazo de registro asigna el corte siguiente, FR-024) en `app/modules/billing_cuts/services.py`

### Interfaz base y migración inicial

- [X] T044 Crear `app/main.py` (FastAPI, middlewares de T014/T015, handlers de T010, archivos estáticos, routers y vistas de todos los módulos, docs solo en desarrollo, `ensure_cuts` al arrancar) y `app/templates/base.html` (barra superior responsive con menú por rol, espacio para la campana y contenedor de mensajes flash)
- [X] T045 [P] Crear los componentes de plantilla `app/templates/components/{status_badge,form_field,money,alert,empty_state,pagination}.html`. `status_badge` usa color e ícono por cada estado del Glosario de estados de [spec.md](./spec.md)
- [X] T046 Generar la migración Alembic `migrations/versions/0001_foundation.py` con las tablas `users`, `system_settings`, `notifications`, `pay_cuts` y `audit_log` (InnoDB, utf8mb4, índices de data-model.md) y la siembra de las 11 claves de `system_settings` con valores de ejemplo
- [X] T047 Implementar el comando `python -m app.cli create-owner --email --name --document` (pide la contraseña por consola o la genera) en `app/cli.py`

**Checkpoint**: la Dueña puede iniciar sesión, ver y cambiar parámetros con historial, y los cortes existen. Empiezan las historias.

---

## Phase 3: User Story 1 - Gestión de usuarios, roles y consentimiento de datos (Priority: P1) 🎯 MVP

**Goal**: la Dueña crea tutores y auxiliares, y registra clientes, acudientes y estudiantes cumpliendo la Ley 1581/1098. RBAC jerárquico activo.

**Independent Test**: quickstart V1 y V2. La Dueña crea a "Ana" (tutor) y "Luis" (auxiliar); un menor sin acudiente es rechazado; Luis recibe 403 al crear usuarios; Ana recibe 403 en `/dashboard`.

### Tests for User Story 1 ⚠️

- [X] T048 [P] [US1] Escribir pruebas unitarias de RBAC en `tests/unit/core/test_rbac.py`: OWNER tiene todos los permisos de ACCOUNTANT más los propios; TUTOR no tiene permisos administrativos
- [X] T049 [P] [US1] Escribir pruebas unitarias de `UserService` en `tests/unit/users/test_user_service.py`: solo OWNER crea usuarios TUTOR o ACCOUNTANT (nunca OWNER); cédula y correo duplicados rechazados; desactivar incrementa `credentials_version`; usuario con movimientos no se elimina
- [X] T050 [P] [US1] Escribir pruebas unitarias de `StudentService` en `tests/unit/clients_packages/test_student_service.py`: menor de 18 sin acudiente → `MINOR_REQUIRES_GUARDIAN`; sin fecha de autorización → `CONSENT_DATE_REQUIRED`; autorización con fecha futura rechazada; acudiente de otro cliente rechazado; adulto sin acudiente aceptado
- [X] T051 [P] [US1] Escribir pruebas de API en `tests/api/test_us1_users.py`: no existe ruta de auto-registro; ACCOUNTANT recibe 403 en `POST /api/v1/users`; TUTOR recibe 403 en `/api/v1/clients`; usuario inactivo no puede iniciar sesión; petición sin CSRF → 403

### Implementation for User Story 1

- [X] T052 [US1] Implementar `UserService` (create con contraseña temporal mostrada una sola vez, update_contact, deactivate, activate, reset_password, list, get) con audit_log en `app/modules/users/services.py` hasta que pase T049
- [X] T053 [US1] Implementar los schemas (validación de cédula numérica de 6–10 dígitos, email y teléfono) y los endpoints `/api/v1/users` de [contracts/rest-api.md](./contracts/rest-api.md) en `app/modules/users/schemas.py` y `app/modules/users/router.py`
- [X] T054 [US1] Implementar las páginas `/usuarios` (lista con filtro por rol y estado, alta, edición, activar o desactivar con confirmación) en `app/modules/users/views.py` y `app/templates/users/{list,form}.html`
- [X] T055 [P] [US1] Implementar las entidades `Client` según data-model.md §3.3 (`Client.full_name`, `Client.document_number` único, `Client.phone`, `Client.email`, `Client.notes`, `Client.is_active`) y `Guardian` según data-model.md §3.4 (`Guardian.client_id`, `Guardian.full_name`, `Guardian.document_type` con enum CC/CE/PA/TI/PPT, `Guardian.document_number`, `Guardian.relationship`, `Guardian.phone`, `Guardian.email`, unique `(client_id, document_type, document_number)`) en `app/modules/clients_packages/models.py`
- [X] T056 [US1] Implementar la entidad `Student` según data-model.md §3.5 (`Student.client_id`, `Student.guardian_id`, `Student.full_name`, `Student.birth_date`, `Student.is_minor_at_registration`, `Student.consent_date`, `Student.consent_support_path`, `Student.is_active`, CHECK menor ⇒ acudiente) con la fábrica `Student.create(...)`, que calcula la mayoría de edad y valida el acudiente del mismo cliente, en `app/modules/clients_packages/models.py`
- [X] T057 [US1] Definir `IClientRepository`, `IGuardianRepository` e `IStudentRepository` en `app/modules/clients_packages/interfaces.py` e implementarlas en `app/modules/clients_packages/repositories.py`
- [X] T058 [US1] Implementar `ClientService` (CRUD de clientes y acudientes) y `StudentService` (create, update, attach_consent_support con `PdfUploadValidator` ampliado a JPG/PNG e `IFileStorage`) en `app/modules/clients_packages/services.py` hasta que pase T050
- [X] T059 [US1] Implementar los schemas y endpoints `/api/v1/clients`, `/clients/{id}/guardians`, `/clients/{id}/students`, `/students/{id}` y `/students/{id}/consent-support` en `app/modules/clients_packages/schemas.py` y `app/modules/clients_packages/router.py`
- [X] T060 [US1] Implementar las páginas `/clientes` y `/clientes/{id}` (estudiantes, acudientes y alta de estudiante con campos de acudiente que aparecen vía HTMX si la fecha de nacimiento indica que es menor) en `app/modules/clients_packages/views.py` y `app/templates/clients/{list,detail,student_form}.html`
- [X] T061 [US1] Generar la migración `migrations/versions/0002_clients.py` con las tablas `clients`, `guardians` y `students` y sus constraints de data-model.md

**Checkpoint**: US1 funciona y se puede demostrar por separado (V1, V2).

---

## Phase 4: User Story 3 - Paquetes de horas prepagados y alertas de deuda/renovación (Priority: P2)

**Goal**: la Dueña crea paquetes individuales o grupales con valor calculado por la tarifa vigente, asigna tutores, marca pagos y salda deudas (cargo extra o descuento del paquete nuevo). El consumo de horas activa la alerta.

**Independent Test**: quickstart V3 y V7. Además, `PackageService.consume()` llamado directamente (sin US2) lleva un paquete de 4 h a −1 h y la alerta aparece en `/paquetes/alertas`.

### Tests for User Story 3 ⚠️

- [X] T062 [P] [US3] Escribir pruebas unitarias de la entidad `HourPackage` en `tests/unit/clients_packages/test_hour_package.py`: INDIVIDUAL exige 1 estudiante y GROUP al menos 2; al menos 1 tutor; `consume()` hasta 0 y hasta negativo activa la alerta; `restore()` con saldo resultante > 0 la desactiva; `settle_debt(EXTRA_CHARGE)` deja el saldo en 0 y calcula el monto; `settle_debt(DEDUCT_FROM_NEW)` cierra el paquete origen y descuenta del destino; los minutos deben ser iguales a la deuda
- [X] T063 [P] [US3] Escribir pruebas unitarias de `PackageService` en `tests/unit/clients_packages/test_package_service.py`: valor = horas × tarifa vigente por tipo con snapshot; el cambio posterior de tarifa no altera el paquete; solo OWNER crea, marca pagado o salda; el paquete destino debe ser del mismo cliente y estar activo; notificación DEBT_ALERT a OWNER al activarse la alerta
- [X] T064 [P] [US3] Escribir una prueba de integración de concurrencia en `tests/integration/test_package_consume_lock.py`: dos consumos simultáneos sobre el mismo paquete con `SELECT … FOR UPDATE` producen el saldo exacto

### Implementation for User Story 3

- [X] T065 [US3] Implementar la entidad `HourPackage` según data-model.md §3.6 (`HourPackage.client_id`, `HourPackage.package_type`, `HourPackage.purchased_minutes`, `HourPackage.balance_minutes`, `HourPackage.applied_rate_per_hour`, `HourPackage.total_value`, `HourPackage.payment_status`, `HourPackage.paid_on`, `HourPackage.paid_marked_by`, `HourPackage.debt_alert_active`, `HourPackage.status`, `HourPackage.created_by`, `HourPackage.version`) y las tablas de asociación `PackageStudent` y `PackageTutor` según data-model.md §3.7 (`package_students.package_id`, `package_students.student_id`, `package_tutors.package_id`, `package_tutors.tutor_id`), con los métodos `consume`, `restore`, `settle_debt`, `mark_paid` y `close`, en `app/modules/clients_packages/models.py` hasta que pase T062
- [X] T066 [US3] Implementar la entidad `DebtSettlement` según data-model.md §3.8 (`DebtSettlement.package_id`, `DebtSettlement.method`, `DebtSettlement.minutes`, `DebtSettlement.target_package_id`, `DebtSettlement.unit_price_per_hour`, `DebtSettlement.amount`, `DebtSettlement.payment_status`, `DebtSettlement.paid_on`, `DebtSettlement.decided_by`, `DebtSettlement.decided_at`, CHECK por método) con el método `mark_paid(paid_on)` en `app/modules/clients_packages/models.py`
- [X] T067 [US3] Definir `IPackageRepository` (incluye `get_for_update(id)`, `list_alerts()`, `list_for_tutor(tutor_id)`) e `IDebtSettlementRepository` en `app/modules/clients_packages/interfaces.py` e implementarlas en `app/modules/clients_packages/repositories.py`
- [X] T068 [US3] Implementar `PackageService` (create con snapshot de `CLIENT_RATE_*`, reassign_tutors con validación de rol TUTOR vía `UserService`, mark_paid, close, settle_debt con snapshot de `EXTRA_HOUR_PRICE`, mark_settlement_paid, list_alerts, y los métodos públicos para otros módulos `get_for_tutor(package_id, tutor_id)`, `consume(package_id, minutes)` y `restore(package_id, minutes)`) con audit_log y notificaciones en `app/modules/clients_packages/services.py` hasta que pasen T063 y T064
- [X] T069 [US3] Implementar los schemas y endpoints `/api/v1/packages` (listado, alta, detalle, `/tutors`, `/mark-paid`, `/close`, `/settle-debt`, `/alerts`) y `/api/v1/debt-settlements/{id}/mark-paid` en `app/modules/clients_packages/schemas.py` y `app/modules/clients_packages/router.py`. La vista del tutor no expone datos del acudiente
- [X] T070 [US3] Implementar las páginas de paquetes dentro de `/clientes/{id}` (alta con valor calculado en vivo vía HTMX, marcar pagado, saldar deuda con las dos opciones explicadas) y `/paquetes/alertas` en `app/modules/clients_packages/views.py` y `app/templates/packages/{form,detail,alerts,settle_debt}.html`
- [X] T071 [US3] Generar la migración `migrations/versions/0003_packages.py` con las tablas `hour_packages`, `package_students`, `package_tutors` y `package_debt_settlements` y sus CHECK e índices de data-model.md

**Checkpoint**: US1 y US3 funcionan; ya se pueden registrar clases sobre paquetes.

---

## Phase 5: User Story 2 - Registro rápido de clases con cálculo automático de honorarios (Priority: P1) 🎯 MVP

**Goal**: el tutor registra clases desde el celular en una sola pantalla. El sistema calcula los honorarios con snapshot de parámetros, descuenta el saldo, asigna el corte y permite correcciones según FR-021.

**Independent Test**: quickstart V4, V5, V6 y V14. Clase presencial de 2 h con $8.000 de materiales = $78.000; $12.000 rechazado; saldo negativo genera alerta sin bloquear.

### Tests for User Story 2 ⚠️

- [X] T072 [P] [US2] Escribir pruebas unitarias de `FeeCalculator` en `tests/unit/sessions/test_fee_calculator.py`: $78.000 (presencial, 2 h, $8.000), $45.000 (virtual, 1,5 h), tarifa grupal aplicada a un paquete GROUP, tope de materiales $10.000 para 2 h, redondeo
- [X] T073 [P] [US2] Escribir pruebas unitarias de la entidad `Session` en `tests/unit/sessions/test_session_entity.py`: `register()` deja PENDIENTE_AUDITORIA; edición del tutor bloqueada con checks o fuera de plazo; edición del auditor exige motivo; transiciones inválidas lanzan `InvalidStateTransition`; APROBADA y LIQUIDADA son inmutables
- [X] T074 [P] [US2] Escribir pruebas unitarias de `SessionService` en `tests/unit/sessions/test_session_service.py` (fakes de `PackageService`, `SettingsService`, `CutQueryPort` y `NotificationService`): rechaza fecha futura, duración fuera de 15–480 o no múltiplo de 15, paquete no asignado o cerrado; registro posterior al plazo asigna el corte siguiente y lo informa; eliminar restituye el saldo; la corrección del auditor registra audit_log con valores anteriores y nuevos y notifica SESSION_CORRECTED; un tutor no ve clases ajenas
- [X] T075 [P] [US2] Escribir pruebas de API en `tests/api/test_us2_sessions.py`: `POST /api/v1/sessions` devuelve total, corte y saldo; 400 MATERIALS_CAP_EXCEEDED con el máximo en el mensaje; 409 STALE_VERSION al editar con una versión vieja; 403 al editar la clase de otro tutor

### Implementation for User Story 2

- [X] T076 [US2] Implementar `FeeCalculator` (entrada: tipo de paquete, duración, modalidad, materiales y parámetros vigentes; salida: tarifa, transporte y tope aplicados, honorarios y total según data-model.md §5) en `app/modules/sessions/fee_calculator.py` hasta que pase T072
- [X] T077 [US2] Implementar la entidad `Session` según data-model.md §3.9 (`Session.tutor_id`, `Session.package_id`, `Session.cut_id`, `Session.original_cut_id`, `Session.session_date`, `Session.duration_minutes`, `Session.modality`, `Session.materials_amount`, `Session.applied_hourly_rate`, `Session.applied_transport`, `Session.applied_materials_cap_per_hour`, `Session.fee_amount`, `Session.total_amount`, `Session.planning_verified`, `Session.feedback_verified` con sus campos `_by`/`_at`, `Session.status`, `Session.invoice_id`, `Session.deleted_at`, `Session.version` como `version_id_col`, CHECK de duración, de materiales y de estado ↔ factura) con los métodos `register`, `edit`, `delete` y una tabla de transiciones permitidas según data-model.md §4.1, en `app/modules/sessions/models.py` hasta que pase T073
- [X] T078 [US2] Definir `ISessionRepository` (get, add, list_by_tutor_cut, list_by_cut, list_by_invoice, hours_by_period) en `app/modules/sessions/interfaces.py` e implementarla excluyendo los borrados lógicos en `app/modules/sessions/repositories.py`
- [X] T079 [US2] Implementar `SessionService.register`, `edit(by, reason)`, `delete(by, reason)`, `list_for_tutor`, `get` y `form_options(tutor)` (con dependencias `PackageService`, `SettingsService`, `CutQueryPort`, `NotificationService`, `UserService` y `AuditLogger` inyectadas en `__init__`) en `app/modules/sessions/services.py` hasta que pase T074
- [X] T080 [US2] Registrar en `Container` la implementación `CutQueryAdapter` como `CutQueryPort` para `SessionService` en `app/core/container.py`
- [X] T081 [US2] Implementar los schemas (duración en minutos, materiales `condecimal(ge=0)`, modalidad enum) y los endpoints `GET /api/v1/sessions/form-options`, `POST/GET /api/v1/sessions`, `GET/PATCH/DELETE /api/v1/sessions/{id}` en `app/modules/sessions/schemas.py` y `app/modules/sessions/router.py`
- [X] T082 [US2] Implementar la página `/tutor/clases/nueva`: un solo formulario mobile-first, selector de paquete/estudiante asignado, botones rápidos de duración (1 h, 1,5 h, 2 h y otra), conmutador presencial/virtual, materiales opcionales y total calculado en vivo vía HTMX, con aviso si la clase se asigna al corte siguiente o si el saldo queda en 0 o negativo. Archivos: `app/modules/sessions/views.py` y `app/templates/sessions/new.html`
- [X] T083 [US2] Implementar la página `/tutor/clases` (clases del corte actual y aplazadas con `status_badge`, editar o eliminar solo si está permitido) en `app/modules/sessions/views.py` y `app/templates/sessions/list.html`
- [X] T084 [US2] Generar la migración `migrations/versions/0004_sessions.py` con la tabla `sessions`, sus índices y CHECK de data-model.md (la FK `invoice_id` se agrega en 0005)

**Checkpoint**: MVP operativo. Usuarios, paquetes y registro de clases con saldo y alertas (V1–V6, V14).

---

## Phase 6: User Story 4 - Corte quincenal: auditoría externa, aprobación y aplazamiento (Priority: P2)

**Goal**: el Auxiliar o la Dueña marcan los checks, aprueban el corte de cada tutor antes de la fecha máxima, se generan los totales de la cuenta de cobro y las clases pendientes pasan al corte siguiente (también al vencer la fecha).

**Independent Test**: quickstart V8 y V9. Con 2 clases, una con ambos checks y otra con solo planeación, al aprobar queda 1 APROBADA y 1 APLAZADA en el corte siguiente; después de la fecha máxima se responde 400 APPROVAL_DEADLINE_PASSED y el job difiere las pendientes.

### Tests for User Story 4 ⚠️

- [X] T085 [P] [US4] Escribir pruebas unitarias de `CutService` en `tests/unit/billing_cuts/test_cut_service.py`: aprobar después de la fecha máxima → APPROVAL_DEADLINE_PASSED; aprobar dos veces el mismo tutor → 409; clases con ambos checks → APROBADA y las demás → APLAZADA en el corte siguiente; `close_expired()` es idempotente y difiere todas las no aprobadas; sin clases aprobadas no se genera cuenta de cobro; los checks solo se marcan con el corte abierto
- [X] T086 [P] [US4] Escribir pruebas unitarias de `SessionService.set_checks`, `approve_and_defer` y `defer_pending` en `tests/unit/sessions/test_session_audit.py`: autor y fecha de cada check, solo ACCOUNTANT u OWNER, aplazada conserva sus checks y cambia `cut_id`
- [X] T087 [P] [US4] Escribir pruebas de API en `tests/api/test_us4_cuts.py`: TUTOR recibe 403 en `/cuts/{id}/audit` y en `/sessions/{id}/checks`; OWNER puede auditar (herencia); la respuesta de aprobación incluye conteos y factura

### Implementation for User Story 4

- [X] T088 [US4] Agregar a la entidad `Session` los métodos `set_check(kind, value, by, now)`, `approve(invoice_id)` y `defer(next_cut_id)` según data-model.md §4.1 en `app/modules/sessions/models.py`
- [X] T089 [US4] Implementar en `SessionService` los métodos públicos `set_checks`, `list_for_cut(cut_id, tutor_id=None)`, `approve_and_defer(cut_id, tutor_id, next_cut_id, invoice_id_provider)` y `defer_pending(cut_id, next_cut_id)` en `app/modules/sessions/services.py` hasta que pase T086
- [X] T090 [US4] Implementar la entidad `CutTutorApproval` según data-model.md §3.11 (`CutTutorApproval.cut_id`, `CutTutorApproval.tutor_id`, `CutTutorApproval.approved_by`, `CutTutorApproval.approved_at`, `CutTutorApproval.approved_sessions`, `CutTutorApproval.deferred_sessions`, unique `(cut_id, tutor_id)`) en `app/modules/billing_cuts/models.py` y su repositorio en `app/modules/billing_cuts/{interfaces,repositories}.py`
- [X] T091 [US4] Implementar `CutService.audit_summary(cut_id)` (por tutor: clases, checks completos e incompletos, aplazadas previas, total estimado, aprobado o no), `approve_tutor(cut_id, tutor_id, by, now)` (valida la fecha máxima y llama a `SessionService.approve_and_defer`; si hay aprobadas llama a `InvoiceService.generate`, que en esta fase es un stub que solo calcula los totales y en US6 se completa con PDF) y `close_expired(now)` en `app/modules/billing_cuts/services.py` hasta que pase T085
- [X] T092 [US4] Implementar `ApprovalDeadlineJob` (llama a `CutService.ensure_cuts` y `close_expired`) en `app/jobs/approval_deadline.py`, el `Scheduler` de APScheduler (diario 00:05 America/Bogota, catch-up al arrancar) en `app/jobs/scheduler.py` y el comando `python -m app.cli run-daily-jobs` en `app/cli.py`
- [X] T093 [US4] Implementar los schemas y endpoints `GET /api/v1/cuts`, `/cuts/current`, `/cuts/{id}/audit`, `POST /cuts/{id}/tutors/{tutor_id}/approve` y `PUT /api/v1/sessions/{id}/checks` en `app/modules/billing_cuts/{schemas,router}.py` y `app/modules/sessions/router.py`
- [X] T094 [US4] Implementar la página `/auditoria/cortes/{id}`: una tarjeta por tutor, checks "Planeación verificada" y "Feedback verificado" que se guardan vía HTMX sin recargar, contador de clases listas y botón "Aprobar corte" con confirmación que muestra cuántas clases se aplazarán y la fecha máxima. Archivos: `app/modules/billing_cuts/views.py` y `app/templates/cuts/audit.html`

**Checkpoint**: la liquidación quincenal funciona (V8, V9).

---

## Phase 7: User Story 6 - Cuenta de cobro en PDF, firma, revisión y desembolso (Priority: P2)

**Goal**: al aprobar el corte se genera la cuenta de cobro en PDF con consecutivo único; el tutor la descarga y sube la versión firmada; el Auxiliar la rechaza o la acepta; la Dueña la marca como pagada y las clases quedan LIQUIDADA.

**Independent Test**: quickstart V10 y V11. Recorrido completo de estados GENERADA → … → PAGADA con notificaciones; permisos y validación de archivo.

### Tests for User Story 6 ⚠️

- [X] T095 [P] [US6] Escribir pruebas unitarias de la entidad `TutorInvoice` en `tests/unit/billing_cuts/test_tutor_invoice.py`: transiciones válidas e inválidas según data-model.md §4.2, el rechazo exige motivo de 10–500 caracteres, `mark_paid` exige fecha ≤ hoy, el total es la suma de los subtotales
- [X] T096 [P] [US6] Escribir pruebas unitarias de `InvoiceService` en `tests/unit/billing_cuts/test_invoice_service.py` (fakes de PDF y almacenamiento): consecutivo `CC-AAAA-NNNNNN` correlativo, snapshot del nombre y la cédula, solo el tutor dueño sube el firmado, solo OWNER marca pagada, el pago llama a `SessionService.settle_sessions` y notifica INVOICE_PAID, el rechazo notifica INVOICE_REJECTED con el motivo, historial de archivos conservado
- [X] T097 [P] [US6] Escribir una prueba de integración en `tests/integration/test_invoice_sequence.py`: dos generaciones concurrentes obtienen consecutivos distintos sin duplicados (`sequences` con FOR UPDATE, unique en `tutor_invoices.number`)
- [X] T098 [P] [US6] Escribir pruebas de API en `tests/api/test_us6_invoices.py`: ACCOUNTANT recibe 403 en `/mark-paid`; otro tutor recibe 403/404 al descargar; `.docx` renombrado → 415; archivo > 5 MB → 413

### Implementation for User Story 6

- [X] T099 [US6] Implementar la entidad `TutorInvoice` según data-model.md §3.12 (`TutorInvoice.number` único, `TutorInvoice.cut_id`, `TutorInvoice.tutor_id`, `TutorInvoice.tutor_full_name`, `TutorInvoice.tutor_document_number`, `TutorInvoice.fees_subtotal`, `TutorInvoice.transport_subtotal`, `TutorInvoice.materials_subtotal`, `TutorInvoice.total`, `TutorInvoice.status`, `TutorInvoice.generated_pdf_path`, `TutorInvoice.approved_by`, `TutorInvoice.approved_at`, `TutorInvoice.paid_by`, `TutorInvoice.disbursement_date`, `TutorInvoice.paid_marked_at`, `TutorInvoice.version`, unique `(cut_id, tutor_id)`) con los métodos `upload_signed`, `reject`, `accept` y `mark_paid` en `app/modules/billing_cuts/models.py` hasta que pase T095
- [X] T100 [US6] Implementar las entidades `SignedFile` según data-model.md §3.13 (`invoice_signed_files.invoice_id`, `invoice_signed_files.storage_path`, `invoice_signed_files.original_filename`, `invoice_signed_files.size_bytes`, `invoice_signed_files.sha256`, `invoice_signed_files.uploaded_by`, `invoice_signed_files.review_status`, `invoice_signed_files.rejection_reason`, `invoice_signed_files.reviewed_by`) y `Sequence` según data-model.md §3.14 (`sequences.name`, `sequences.next_value`) en `app/modules/billing_cuts/models.py`
- [X] T101 [US6] Definir `IInvoiceRepository`, `ISignedFileRepository` e `ISequenceRepository` (`next_value(name)` con FOR UPDATE) en `app/modules/billing_cuts/interfaces.py` e implementarlas en `app/modules/billing_cuts/repositories.py`
- [X] T102 [US6] Implementar `InvoicePdfBuilder` (arma el documento con consecutivo, fecha de corte, nombre y cédula del tutor, tabla de clases aprobadas con fecha, estudiante/paquete, duración, modalidad y valor, subtotales de honorarios, transporte y materiales, y total en COP; usa `IPdfGenerator`) en `app/modules/billing_cuts/invoice_pdf.py`
- [X] T103 [US6] Completar `InvoiceService` (generate con consecutivo, PDF y almacenamiento en `IFileStorage`, que reemplaza el stub de T091; upload_signed con `PdfUploadValidator` y `MAX_UPLOAD_MB`; reject; accept; mark_paid, que llama a `SessionService.settle_sessions`; list; get; download) con audit_log y notificaciones INVOICE_GENERATED, INVOICE_REJECTED e INVOICE_PAID en `app/modules/billing_cuts/services.py` hasta que pasen T096 y T097
- [X] T104 [US6] Agregar `Session.settle()` en `app/modules/sessions/models.py` y `SessionService.settle_sessions(invoice_id)` en `app/modules/sessions/services.py`
- [X] T105 [US6] Implementar los schemas y endpoints `/api/v1/invoices` (listado, detalle, `/pdf`, `/signed`, `/signed/{file_id}`, `/reject`, `/accept`, `/mark-paid`) con descargas en streaming y verificación de pertenencia en `app/modules/billing_cuts/schemas.py` y `app/modules/billing_cuts/router.py`
- [X] T106 [US6] Implementar la página `/tutor/cuentas` (lista con `status_badge`, descargar PDF, subir el firmado desde el celular, motivo del último rechazo visible) en `app/modules/billing_cuts/views.py` y `app/templates/invoices/tutor_list.html`
- [X] T107 [US6] Implementar la página `/cuentas` (filtro por estado, vista del PDF firmado, rechazar con motivo, aceptar y, solo para OWNER, marcar pagada con fecha de desembolso) en `app/modules/billing_cuts/views.py` y `app/templates/invoices/{admin_list,review}.html`
- [X] T108 [US6] Generar la migración `migrations/versions/0005_billing.py` con las tablas `cut_tutor_approvals`, `tutor_invoices`, `invoice_signed_files` y `sequences`, la FK `sessions.invoice_id`, y los CHECK e índices de data-model.md

**Checkpoint**: el ciclo de pago al tutor está completo (V10, V11).

---

## Phase 8: User Story 5 - Notificaciones internas (campana de alertas) (Priority: P3)

**Goal**: campana con contador de no leídas en todas las páginas, recordatorio automático el día límite de registro, novedades manuales del Auxiliar y bandeja de notificaciones.

**Independent Test**: quickstart V12. Recordatorio el día 14 para un tutor sin clases y sin duplicados; novedad manual visible y marcable como leída.

### Tests for User Story 5 ⚠️

- [X] T109 [P] [US5] Escribir pruebas unitarias de `NotificationService` y `RegistrationReminderJob` en `tests/unit/notifications/test_notifications.py`: el recordatorio solo llega a tutores activos sin clases en el periodo, solo el día del plazo de registro, es idempotente (`PayCut.reminder_sent_at`); `send_manual` exige ACCOUNTANT u OWNER; `mark_read` solo por el destinatario
- [X] T110 [P] [US5] Escribir pruebas de API en `tests/api/test_us5_notifications.py`: el contador de no leídas es propio, marcar la notificación de otro usuario → 404, `read-all`

### Implementation for User Story 5

- [X] T111 [US5] Agregar a `NotificationService` los métodos `send_manual(tutor_ids, title, message, by)`, `list_for(user, unread)`, `unread_count(user)`, `mark_read(id, user)` y `mark_all_read(user)` en `app/modules/notifications/services.py` hasta que pase T109
- [X] T112 [US5] Implementar `RegistrationReminderJob` (usa `CutService`, `SessionService.tutors_with_sessions(cut_id)` y `UserService.list(role=TUTOR, active=True)`) en `app/jobs/registration_reminder.py`, registrarlo en `app/jobs/scheduler.py` y en `run-daily-jobs`, y agregar `SessionService.tutors_with_sessions` en `app/modules/sessions/services.py`
- [X] T113 [US5] Implementar los schemas y endpoints `/api/v1/notifications` (listado, `/unread-count`, `/{id}/read`, `/read-all`, `/send`) en `app/modules/notifications/schemas.py` y `app/modules/notifications/router.py`
- [X] T114 [US5] Implementar el componente campana (contador con `hx-get` cada 60 s y desplegable con las últimas 5) en `app/templates/components/bell.html`, incluirlo en `app/templates/base.html` y crear las páginas `/notificaciones` (bandeja) y "Enviar novedad" (Auxiliar) en `app/modules/notifications/views.py` y `app/templates/notifications/{inbox,send}.html`

**Checkpoint**: notificaciones visibles para todos los roles (V12).

---

## Phase 9: User Story 7 - Dashboard financiero de la Dueña (Priority: P3)

**Goal**: indicadores de ingresos (paquetes y cargos extra por estado de pago), egresos (cuentas pagadas y pendientes), alertas activas y horas dictadas por periodo.

**Independent Test**: quickstart V13. Las cifras coinciden con la suma manual de los datos del periodo; Auxiliar y Tutor reciben 403.

### Tests for User Story 7 ⚠️

- [X] T115 [P] [US7] Escribir pruebas unitarias de `DashboardService` en `tests/unit/dashboard/test_dashboard_service.py` (fakes de los servicios de origen): totales por periodo (quincena, mes, rango), ingresos pagados y pendientes, egresos PAGADA frente a GENERADA/FIRMADA_SUBIDA/RECHAZADA/APROBADA_PAGO, horas totales y por tutor, lista de alertas
- [X] T116 [P] [US7] Escribir pruebas de API en `tests/api/test_us7_dashboard.py`: ACCOUNTANT y TUTOR → 403; OWNER → 200 con la estructura del contrato

### Implementation for User Story 7

- [X] T117 [US7] Agregar los métodos de consulta agregada para otros módulos: `PackageService.income_summary(from, to)` en `app/modules/clients_packages/services.py`, `InvoiceService.expense_summary(from, to)` en `app/modules/billing_cuts/services.py` y `SessionService.hours_summary(from, to)` en `app/modules/sessions/services.py`
- [X] T118 [US7] Implementar `DashboardService.summary(period)` (solo consume los servicios de T117 y `PackageService.list_alerts`; sin repositorios propios) en `app/modules/dashboard/services.py` hasta que pase T115
- [X] T119 [US7] Implementar los schemas y el endpoint `GET /api/v1/dashboard/summary` (filtros `from`/`to`, `cut_id`, `month`) en `app/modules/dashboard/schemas.py` y `app/modules/dashboard/router.py`
- [X] T120 [US7] Implementar la página `/dashboard`: tarjetas de indicadores en COP, selector de periodo, tabla de alertas con enlace al paquete y tabla de horas por tutor, legible en celular. Archivos: `app/modules/dashboard/views.py` y `app/templates/dashboard/index.html`

**Checkpoint**: todas las historias funcionan por separado.

---

## Phase 10: Polish & Cross-Cutting Concerns

**Purpose**: calidad, seguridad y validación final

- [X] T121 [P] Revisar que todos los mensajes de error, etiquetas de estado y textos de las plantillas estén en español claro y usen el formato COP y DD/MM/AAAA (`app/templates/**`, `app/core/exceptions.py`)
- [X] T122 [P] Revisar la usabilidad móvil a 360–375 px de las páginas del tutor (`/tutor/clases/nueva`, `/tutor/clases`, `/tutor/cuentas`) y ajustar `app/templates/**` para que no haya desplazamiento horizontal y los objetivos táctiles midan ≥ 44 px
- [X] T123 [P] Configurar el logging estructurado JSON sin datos personales (sin documentos, correos ni teléfonos) en `app/core/logging.py` y conectarlo en `app/main.py`
- [X] T124 Revisar la seguridad contra OWASP Top 10 según research.md R-13: cobertura de `require()` en todos los routers (prueba que recorre `app.routes` y falla si un endpoint no público no tiene dependencia de permiso) en `tests/api/test_route_permissions.py`
- [X] T125 [P] Escribir una prueba de integración de las restricciones de BD en `tests/integration/test_db_constraints.py`: los CHECK de `sessions`, `students`, `hour_packages`, `package_debt_settlements`, `tutor_invoices` e `invoice_signed_files` y los unique de data-model.md rechazan datos inválidos insertados directamente
- [X] T126 Ejecutar `pytest --cov=app` y alcanzar ≥ 90% de cobertura en `services.py` de `sessions`, `clients_packages`, `billing_cuts`, `settings` y en `app/core/security`; agregar las pruebas que falten en `tests/unit/`
- [X] T127 Ejecutar `ruff check .`, `mypy app` y `lint-imports` sin errores
- [X] T128 Crear `README.md` con la descripción, los requisitos, el arranque (remite a [quickstart.md](./quickstart.md)), la arquitectura de módulos y los comandos de prueba
- [ ] T129 *(parcial: cobertura automatizada registrada en checklists/validation.md; falta la corrida manual en dispositivo y MySQL)* Ejecutar la validación manual V1–V14 de [quickstart.md](./quickstart.md) en celular y escritorio y registrar el resultado en `specs/001-tutorela-core-platform/checklists/validation.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias.
- **Foundational (Phase 2)**: depende de Setup y BLOQUEA todas las historias.
- **US1 (Phase 3)**: depende de Foundational.
- **US3 (Phase 4)**: depende de US1 (clientes, estudiantes y tutores para asignar).
- **US2 (Phase 5)**: depende de US3 (paquete asignado).
- **US4 (Phase 6)**: depende de US2 (clases que auditar).
- **US6 (Phase 7)**: depende de US4 (aprobación de corte que genera la cuenta).
- **US5 (Phase 8)**: depende de Foundational (núcleo de notificaciones) y de US2 para el recordatorio. Se puede hacer en paralelo con US4/US6.
- **US7 (Phase 9)**: depende de US3, US2 y US6 (fuentes de los indicadores).
- **Polish (Phase 10)**: depende de todas las historias que se vayan a entregar.

### Grafo de historias

```text
Foundational ─► US1 ─► US3 ─► US2 ─┬─► US4 ─► US6 ─┐
                                   │               ├─► US7 ─► Polish
                                   └─► US5 ────────┘
```

### Within Each User Story

- Pruebas primero (deben fallar) → entidades → interfaces y repositorios → servicios → endpoints → vistas → migración.
- La migración de cada historia se puede escribir apenas sus entidades estén definidas.
- Ninguna tarea de un módulo importa `models` o `repositories` de otro: solo `services`, `schemas` o puertos (lo verifica T007).

### Parallel Opportunities

- Setup: T003–T007 en paralelo tras T001–T002.
- Foundational: T010–T015, T017, T018, T021–T024 en paralelo; T033 junto con T028.
- Dentro de cada historia, todas las pruebas [P] en paralelo, y las entidades [P] de archivos distintos.
- US5 en paralelo con US4 y US6 (otro desarrollador).

---

## Parallel Example: User Story 2

```bash
# Pruebas de US2 en paralelo (deben fallar al inicio):
Task: "T072 Pruebas unitarias de FeeCalculator en tests/unit/sessions/test_fee_calculator.py"
Task: "T073 Pruebas unitarias de la entidad Session en tests/unit/sessions/test_session_entity.py"
Task: "T074 Pruebas unitarias de SessionService en tests/unit/sessions/test_session_service.py"
Task: "T075 Pruebas de API en tests/api/test_us2_sessions.py"

# Luego, en paralelo (archivos distintos):
Task: "T076 FeeCalculator en app/modules/sessions/fee_calculator.py"
Task: "T077 Entidad Session en app/modules/sessions/models.py"
```

## Parallel Example: User Story 6

```bash
Task: "T095 Pruebas de TutorInvoice en tests/unit/billing_cuts/test_tutor_invoice.py"
Task: "T096 Pruebas de InvoiceService en tests/unit/billing_cuts/test_invoice_service.py"
Task: "T097 Prueba de consecutivo concurrente en tests/integration/test_invoice_sequence.py"
Task: "T098 Pruebas de API en tests/api/test_us6_invoices.py"
```

---

## Implementation Strategy

### MVP primero (US1 + US3 + US2)

1. Phase 1 Setup → Phase 2 Foundational.
2. US1: usuarios, clientes y consentimiento → validar V1 y V2.
3. US3: paquetes y alertas → validar V3 y V7.
4. US2: registro móvil de clases → validar V4–V6 y V14.
5. **PARAR Y VALIDAR**: demo con tutores reales registrando clases desde el celular.

### Entrega incremental

6. US4 (corte y aplazamiento) → V8 y V9.
7. US6 (cuenta de cobro y pago) → V10 y V11. Aquí se completa el ciclo de liquidación quincenal.
8. US5 (campana) → V12.
9. US7 (dashboard) → V13.
10. Polish → V1–V14 completos.

### Equipo en paralelo

- Después de US2: desarrollador A en US4 → US6; desarrollador B en US5; luego ambos en US7 y Polish.

---

## Notes

- [P] = archivos distintos, sin dependencias pendientes.
- Las citas `data-model.md Entidad.campo` remiten a la definición canónica; no se repiten aquí las restricciones.
- Toda regla de negocio va en entidades o servicios, nunca en routers ni plantillas (Principio II).
- Ningún valor de negocio queda en el código; todo se lee de `SettingsService` (Principio III).
- Hacer commit al terminar cada tarea o grupo lógico (el proyecto todavía no es un repositorio git: ejecutar `git init` antes de empezar).
- Detenerse en cada checkpoint para validar la historia de forma independiente.
