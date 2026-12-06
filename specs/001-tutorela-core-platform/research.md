# Research: Tutorela — Decisiones técnicas (Phase 0)

**Feature**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md) | **Date**: 2026-12-05

Cada decisión resuelve un punto abierto del Technical Context. Formato: Decisión / Justificación /
Alternativas consideradas.

---

## R-01. Generación de PDF de cuentas de cobro

- **Decisión**: ReportLab (Platypus) detrás de `IPdfGenerator` → implementación `ReportLabPdfGenerator`.
- **Justificación**: es Python puro con wheels para Windows y Linux; WeasyPrint exige librerías nativas
  (Pango/GTK) difíciles de instalar en Windows, que es el entorno de desarrollo del equipo. Las cuentas
  de cobro son documentos tabulares simples que Platypus resuelve bien (tablas, encabezados,
  totales).
- **Alternativas**: WeasyPrint (HTML→PDF, más cómodo para diseñar, pero con dependencias nativas);
  xhtml2pdf (CSS limitado). Gracias a `IPdfGenerator`, cambiar después no afecta los servicios.

## R-02. Almacenamiento de archivos (PDF generados, firmados y soportes de autorización)

- **Decisión**: `IFileStorage` → `LocalFileStorage` sobre un directorio configurable (`STORAGE_ROOT`),
  fuera de la carpeta pública. Nombres generados por el sistema (UUID), nunca el nombre enviado por el
  usuario. Descarga solo a través de endpoints que verifican permisos.
- **Justificación**: cumple el requerimiento con mínima infraestructura; la abstracción permite migrar a
  almacenamiento de objetos (S3/compatible) sin tocar servicios. Evita path traversal y exposición
  directa de documentos con datos personales (Ley 1581).
- **Validación de carga**: extensión `.pdf`, firma de archivo `%PDF-` en los primeros bytes, tamaño
  ≤ 5 MB (parámetro), MIME `application/pdf`.
- **Alternativas**: guardar BLOBs en MySQL (infla la base y los respaldos); S3 desde el día uno
  (costo y complejidad innecesarios para ~30 usuarios).

## R-03. Frontend

- **Decisión**: renderizado del lado del servidor con **Jinja2 + HTMX + Tailwind CSS** servido por la
  misma aplicación FastAPI. Tailwind se compila con el **binario standalone** (sin Node.js). Cada
  módulo tiene sus vistas (`views.py`) y plantillas; la API JSON (`router.py`) se mantiene para
  pruebas, integraciones y llamadas HTMX que devuelvan fragmentos.
- **Justificación**: coherente con el monolito (un solo despliegue), pocas piezas para un equipo
  pequeño, páginas livianas y rápidas en celular, formularios progresivos sin SPA. HTMX permite
  marcar checks, aprobar y actualizar la campana sin recargar la página.
- **Alternativas**: SPA en React/Vue (segundo proyecto, build de Node, duplicación de validación y
  auth); Jinja2 sin HTMX (más recargas y clics, peor UX móvil).

## R-04. Autenticación y sesión

- **Decisión**: login con correo + contraseña. Contraseñas con **Argon2id** (`argon2-cffi`). Se emite un
  **JWT de acceso** (HS256, expiración 8 h, claims `sub`, `role`, `ver`) almacenado en **cookie
  HttpOnly, Secure, SameSite=Lax**. Protección CSRF con token sincronizado (doble envío en cabecera
  `X-CSRF-Token` / campo oculto) para todas las peticiones que modifican estado. El claim `ver`
  (versión de credenciales del usuario) permite invalidar sesiones al desactivar un usuario o cambiar
  su contraseña.
- **Justificación**: el usuario pidió JWT; en una app con plantillas del servidor la cookie HttpOnly
  evita exponer el token a JavaScript (XSS). Argon2id es la recomendación actual de OWASP.
- **Rate limiting**: máximo 5 intentos fallidos de login por cuenta/IP en 15 minutos (bloqueo temporal),
  implementado en memoria del proceso (despliegue de una instancia).
- **Alternativas**: sesiones de servidor en tabla (válido, pero el usuario pidió JWT); bcrypt (válido,
  límite de 72 bytes).

## R-05. RBAC jerárquico

- **Decisión**: enumeración `Role` con jerarquía explícita `OWNER ⊇ ACCOUNTANT`, y `TUTOR` separado.
  Permisos declarados como constantes (`Permission.AUDIT_SESSIONS`, `Permission.MARK_INVOICE_PAID`…) y
  un mapa `ROLE_PERMISSIONS` en `app/core/security/rbac.py`, donde el set de OWNER se construye como
  `ACCOUNTANT ∪ {permisos propios}`. Dependencia FastAPI `require(permission)` en cada endpoint +
  verificación de pertenencia (ownership) dentro de los servicios.
- **Justificación**: la herencia queda en un solo lugar y es probable con pruebas unitarias; la
  verificación en servicios garantiza el control aunque se agregue un nuevo endpoint.
- **Alternativas**: tabla de permisos editable (innecesaria: los roles son fijos por constitución).

## R-06. Tareas programadas (recordatorio día 14/29 y vencimiento de aprobación)

- **Decisión**: **APScheduler** (`AsyncIOScheduler`) dentro del proceso, con dos jobs diarios
  (00:05 hora `America/Bogota`):
  1. `RegistrationReminderJob`: el día límite de registro notifica a tutores activos sin clases.
  2. `ApprovalDeadlineJob`: al vencer la fecha máxima de aprobación cierra el corte y traslada las
     clases no aprobadas al siguiente.
  Ambos son **idempotentes** (marcas `reminder_sent_at`, `closed_at` en `pay_cuts`) y existe además un
  "catch-up" al arrancar la aplicación y antes de operaciones de corte, para no depender de que el
  proceso esté vivo a medianoche.
- **Justificación**: evita infraestructura adicional (cron externo, Celery/Redis) para un volumen
  bajo; la idempotencia y el catch-up cubren reinicios.
- **Alternativas**: cron del SO llamando un comando CLI (válido como respaldo; se expone también
  `python -m app.cli run-daily-jobs`); Celery beat (excesivo).

## R-07. Parámetros con historial (`system_settings`)

- **Decisión**: tabla **append-only** con una fila por versión de cada parámetro
  (`key`, `value`, `valid_from`, `changed_by`, `reason`). El valor vigente en una fecha es la fila con
  mayor `valid_from ≤ fecha`. Nunca se hace UPDATE ni DELETE. `SettingsService.get(key, at=fecha)`.
  Además, cada clase y paquete guarda una **copia (snapshot)** de los valores aplicados.
- **Justificación**: cumple FR-010 (historial consultable por fecha) y el Principio III (cortes
  reproducibles). Los snapshots evitan recalcular con valores nuevos.
- **Alternativas**: tabla clave-valor con tabla de auditoría aparte (dos fuentes de verdad); columnas
  fijas en una fila (no versionable).

## R-08. Representación de dinero y tiempo

- **Decisión**: dinero en `DECIMAL(12,2)` (MySQL) / `Decimal` (Python), redondeo `ROUND_HALF_UP` a
  pesos enteros al presentar. Duración en **minutos enteros** (`SMALLINT UNSIGNED`, múltiplo de 15,
  1–480). Saldo de paquetes en minutos con signo (`INT`). Fechas y horas en UTC en BD
  (`DATETIME(6)`), presentación en `America/Bogota`; fechas de negocio (clase, corte) como `DATE`.
- **Justificación**: evita errores de coma flotante en liquidaciones (SC-002); los minutos enteros
  representan exactamente fracciones de 15 min.
- **Alternativas**: float (inexacto); horas decimales (redondeos).

## R-09. Cálculo de cortes quincenales

- **Decisión**: clase utilitaria `CutCalendar` en `app/shared/cut_calendar.py` (pura, sin BD) que,
  dados los parámetros `cut_days` (por defecto `[15, 30]`), `registration_offset_days` (1) y
  `approval_deadline_offset_days` (0 = mismo día de corte, a las 23:59:59), calcula para cualquier
  fecha: periodo (inicio–fin), fecha de corte, plazo de registro y fecha máxima de aprobación.
  Si el día de corte no existe en el mes (30 en febrero), se usa el último día del mes.
  Periodos: cada periodo termina en su fecha de corte y empieza el día siguiente al corte
  anterior (1.ª quincena = día 1 → 15; 2.ª quincena = día 16 → 30). En meses de 31 días, el día 31
  pertenece al periodo siguiente (corte del 15 del mes siguiente).
- **Justificación**: lógica crítica aislada, 100% probable con pruebas parametrizadas (bordes de
  febrero, bisiestos, fin de año).
- **Alternativas**: tabla precargada de calendarios (menos flexible ante cambios de parámetros).

## R-10. Comunicación entre módulos y transacciones

- **Decisión**: cada servicio recibe sus dependencias por constructor (`__init__`), incluidos otros
  servicios (nunca repositorios ajenos). Un **contenedor de composición** (`app/core/container.py`)
  arma el grafo por request usando una única `Session` SQLAlchemy (Unit of Work): todas las operaciones
  de un caso de uso comparten la transacción y se confirman al final del request
  (`commit` en la dependencia `get_uow`). Las dependencias entre módulos son acíclicas (ver plan).
  Las claves foráneas entre tablas de módulos distintos sí existen en BD (integridad referencial),
  pero el código de un módulo solo importa `services.py`/`schemas.py` (DTOs) de otro.
- **Verificación automática**: prueba de arquitectura con `import-linter` (contratos "independence" y
  "layers") que falla si un módulo importa `models`/`repositories` de otro.
- **Justificación**: aplica el Principio I de forma verificable y mantiene atomicidad (p. ej.,
  registrar clase + descontar saldo + activar alerta en una sola transacción).
- **Alternativas**: bus de eventos interno (útil después; hoy agrega indirección); tablas sin FK
  (pierde integridad).

## R-11. Concurrencia en saldos y consecutivos

- **Decisión**: el descuento de saldo usa `SELECT … FOR UPDATE` sobre la fila del paquete dentro de la
  transacción. El consecutivo de cuentas de cobro usa una tabla `sequences` con bloqueo de fila
  (`FOR UPDATE`) para garantizar números únicos sin huecos por fallos; además, `UNIQUE` sobre
  `tutor_invoices.number`. Bloqueo optimista (`version_id_col`) en `sessions` y `tutor_invoices`
  para evitar ediciones concurrentes silenciosas (auditor vs tutor).
- **Justificación**: dos tutores pueden registrar a la vez sobre un paquete grupal; el consecutivo debe
  ser irrepetible (FR-034).
- **Alternativas**: `AUTO_INCREMENT` como consecutivo (deja huecos y acopla el número al id).

## R-12. Estrategia de pruebas

- **Decisión**:
  - **Unitarias** (Pytest, sin BD): entidades de dominio (transiciones de estado), `FeeCalculator`,
    `CutCalendar`, RBAC y servicios críticos con **repositorios falsos en memoria** que implementan las
    interfaces `ABC` (`FakePackageRepository`, `FakePdfGenerator`, `InMemoryFileStorage`).
  - **Integración**: servicios + repositorios reales contra **MySQL 8 real** (contenedor Docker o
    instancia local de pruebas), migraciones Alembic aplicadas, cada prueba en una transacción con
    rollback.
  - **API**: `httpx.AsyncClient` sobre la app FastAPI para permisos (401/403), validaciones (422) y
    flujos completos de las historias de usuario.
  - **Arquitectura**: `import-linter` en CI.
  - Cobertura mínima del 90% en los servicios críticos (Principio IX): `SessionService`,
    `PackageService`, `CutService`, `InvoiceService`, `StudentService` (validación de menores), RBAC.
  - `freezegun`/`time-machine` para fechas de corte.
- **Justificación**: los repositorios falsos hacen las pruebas de reglas de negocio rápidas y
  deterministas; MySQL real evita diferencias de dialecto (SQLite no reproduce `FOR UPDATE`, `DECIMAL`
  ni collations).
- **Alternativas**: SQLite en memoria para integración (diferencias de comportamiento).

## R-13. Seguridad transversal (OWASP Top 10)

- **Decisión**:
  - A01 Control de acceso: `require(permission)` + ownership en servicios; IDs no secuenciales
    expuestos no son la defensa, pero las pruebas de API cubren acceso cruzado entre tutores.
  - A02 Criptografía: Argon2id, `SECRET_KEY` desde entorno, HTTPS obligatorio en producción
    (cookies `Secure`, HSTS).
  - A03 Inyección: solo consultas parametrizadas vía SQLAlchemy; autoescape de Jinja2 activo;
    validación Pydantic v2 con tipos estrictos y límites (`constr`, `condecimal`, `conint`).
  - A04 Diseño inseguro: máquinas de estado en entidades; reglas en servicios.
  - A05 Configuración: cabeceras de seguridad (CSP sin `unsafe-inline` salvo hash de HTMX,
    `X-Content-Type-Options`, `X-Frame-Options: DENY`), docs de OpenAPI deshabilitadas en producción.
  - A07 Autenticación: rate limiting de login, invalidación por `ver`.
  - A08 Integridad: dependencias fijadas (`requirements.lock` / `uv.lock`), validación de PDF.
  - A09 Registro: `audit_log` para acciones críticas + logging estructurado JSON sin datos personales.
- **Alternativas**: n/a (requisito constitucional).

## R-14. Datos personales (Ley 1581/1098)

- **Decisión**: la mayoría de edad se calcula con `birth_date` al momento del registro (18 años). Para
  menores, `guardian_*` obligatorios (validados en `Student` y en `StudentService`, y reforzados con
  `CHECK` en BD sobre `consent_date NOT NULL`). Soporte de autorización opcional en `IFileStorage`.
  Los tutores solo ven nombre del estudiante y paquete asignado (minimización); los datos del acudiente
  solo los ven Dueña y Auxiliar.
- **Justificación**: Principio VIII; minimización de datos expuestos.
- **Alternativas**: cifrado de columnas (se evalúa en una fase futura; hoy se prioriza control de
  acceso y TLS).

## R-15. Herramientas de desarrollo

- **Decisión**: gestor `uv` (o `pip` + `requirements.txt`), `ruff` (lint + formato), `mypy` en modo
  estricto para `app/`, `pre-commit`. Configuración con `pydantic-settings` (`.env` no versionado,
  `.env.example` sí).
- **Justificación**: estándar moderno del ecosistema, rápido en Windows.
- **Alternativas**: poetry, black + flake8.
