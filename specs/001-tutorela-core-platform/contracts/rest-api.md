# Contrato REST API — Tutorela v1

**Base**: `/api/v1` · JSON UTF-8 · Autenticación: cookie HttpOnly `tutorela_access` (JWT) + cabecera
`X-CSRF-Token` en métodos que modifican estado (POST/PUT/PATCH/DELETE).
Montos: string decimal (`"78000.00"`). Fechas: `YYYY-MM-DD`. Fechas-hora: ISO 8601 con zona.

Roles: **O** = Dueña (OWNER), **A** = Auxiliar Contable (ACCOUNTANT), **T** = Tutor.
La Dueña tiene implícitamente todo lo marcado **A**. "T (propio)" = solo sus recursos.

## Convenciones de error

Todas las respuestas de error usan el mismo cuerpo, con mensaje en español:

```json
{ "error": { "code": "MATERIALS_CAP_EXCEEDED", "message": "Los materiales superan el máximo permitido de $10.000 para una clase de 2 horas.", "fields": { "materials_amount": "Máximo $10.000" } } }
```

| HTTP | Uso |
|------|-----|
| 400 | Regla de negocio violada (`MATERIALS_CAP_EXCEEDED`, `MINOR_REQUIRES_GUARDIAN`, `APPROVAL_DEADLINE_PASSED`…) |
| 401 | Sin sesión o sesión inválida |
| 403 | Rol sin permiso o recurso ajeno |
| 404 | Recurso inexistente (también para recursos ajenos cuando revelar existencia sea sensible) |
| 409 | Transición de estado inválida (`INVALID_STATE_TRANSITION`) o conflicto de versión (`STALE_VERSION`) |
| 413 | Archivo demasiado grande |
| 415 | Tipo de archivo no permitido |
| 422 | Validación de formato de entrada (Pydantic) |
| 429 | Demasiados intentos de inicio de sesión |

Listados: `?page=1&page_size=20` (máx. 100) → `{ "items": [...], "total": n, "page": 1, "page_size": 20 }`.

---

## auth

| Método | Ruta | Rol | Descripción |
|--------|------|-----|-------------|
| POST | `/auth/login` | público | `{email, password}` → 204 + cookies (`tutorela_access`, `tutorela_csrf`). 401 genérico ante error. 429 tras 5 fallos/15 min. |
| POST | `/auth/logout` | autenticado | Borra cookies. 204. |
| GET | `/auth/me` | autenticado | `{id, full_name, role, permissions[], must_change_password}` |
| POST | `/auth/change-password` | autenticado | `{current_password, new_password}` (mín. 10 caracteres). Incrementa `credentials_version`. |

## users

| Método | Ruta | Rol | Descripción |
|--------|------|-----|-------------|
| GET | `/users?role=TUTOR&active=true&q=` | O, A (solo lectura de tutores) | Listado |
| POST | `/users` | O | `{role: TUTOR\|ACCOUNTANT, full_name, document_number, email, phone}` → 201 con contraseña temporal mostrada una sola vez. |
| GET | `/users/{id}` | O, A | Detalle |
| PATCH | `/users/{id}` | O | Edita datos de contacto |
| POST | `/users/{id}/deactivate` · `/users/{id}/activate` | O | Cambia estado; desactivar invalida sesiones. |
| POST | `/users/{id}/reset-password` | O | Nueva contraseña temporal |

## settings

| Método | Ruta | Rol | Descripción |
|--------|------|-----|-------------|
| GET | `/settings` | O, A | Valores vigentes de todos los parámetros |
| GET | `/settings/{key}/history` | O | Historial completo (valor, vigente desde, usuario, motivo) |
| GET | `/settings/{key}?at=2026-11-30` | O, A | Valor vigente en una fecha (FR-010) |
| POST | `/settings/{key}` | O | `{value, valid_from?, reason?}` → nueva versión (nunca sobrescribe) |

## clients_packages

| Método | Ruta | Rol | Descripción |
|--------|------|-----|-------------|
| GET/POST | `/clients` | O (A lectura) | Listar / crear cliente |
| GET/PATCH | `/clients/{id}` | O (A lectura) | Detalle (incluye estudiantes, acudientes, paquetes) / editar |
| POST | `/clients/{id}/guardians` | O | Crear acudiente |
| POST | `/clients/{id}/students` | O | `{full_name, birth_date, consent_date, guardian_id?}` → 400 `MINOR_REQUIRES_GUARDIAN` si es menor sin acudiente; 400 `CONSENT_DATE_REQUIRED`. |
| PATCH | `/students/{id}` | O | Editar estudiante |
| PUT | `/students/{id}/consent-support` | O | multipart PDF/JPG/PNG ≤ 5 MB (soporte opcional) |
| GET | `/students/{id}/consent-support` | O, A | Descarga protegida |
| GET | `/packages?client_id=&status=&alert=true` | O, A; T (propios asignados, campos mínimos) | Listado |
| POST | `/packages` | O | `{client_id, package_type, hours, student_ids[], tutor_ids[]}` → valor calculado con tarifa vigente |
| GET | `/packages/{id}` | O, A; T (asignado, sin datos del acudiente) | Detalle con saldo y movimientos |
| PATCH | `/packages/{id}/tutors` | O | Reasignar tutores |
| POST | `/packages/{id}/mark-paid` | O | `{paid_on}` (FR-016) |
| POST | `/packages/{id}/close` | O | Cierra paquete |
| POST | `/packages/{id}/settle-debt` | O | `{method: EXTRA_CHARGE}` o `{method: DEDUCT_FROM_NEW, target_package_id}` (FR-015) |
| POST | `/debt-settlements/{id}/mark-paid` | O | `{paid_on}` para cargos extra |
| GET | `/packages/alerts` | O, A | Paquetes con alerta de deuda/renovación activa |

## sessions

| Método | Ruta | Rol | Descripción |
|--------|------|-----|-------------|
| GET | `/sessions/form-options` | T | Paquetes/estudiantes asignados + parámetros vigentes para calcular en vivo |
| POST | `/sessions` | T | `{package_id, session_date, duration_minutes, modality, materials_amount?}` → 201 `{id, total_amount, cut: {cut_date, deferred_to_next: bool}, package_balance_minutes, debt_alert}` |
| GET | `/sessions?cut_id=&tutor_id=&status=` | T (propias); A | Listado |
| GET | `/sessions/{id}` | T (propia); A | Detalle |
| PATCH | `/sessions/{id}` | T (propia, ≤ plazo, sin checks); A (`reason` obligatorio) | Corregir; `version` obligatorio (409 si desactualizado) |
| DELETE | `/sessions/{id}` | T (propia, ≤ plazo, sin checks); A (`reason` obligatorio) | Borrado lógico; restituye saldo |
| PUT | `/sessions/{id}/checks` | A | `{planning_verified: bool, feedback_verified: bool, version}` |

## billing_cuts

| Método | Ruta | Rol | Descripción |
|--------|------|-----|-------------|
| GET | `/cuts?year=` | A; T (fechas) | Cortes con fechas de corte, plazo de registro y fecha máx. de aprobación |
| GET | `/cuts/current` | autenticado | Corte abierto actual |
| GET | `/cuts/{id}/audit` | A | Resumen por tutor: clases, checks completos/incompletos, aplazadas previas, total estimado, aprobado sí/no |
| POST | `/cuts/{id}/tutors/{tutor_id}/approve` | A | Aprueba el corte del tutor → 200 `{approved_sessions, deferred_sessions, invoice: {id, number, total} \| null}`; 400 `APPROVAL_DEADLINE_PASSED`; 409 si ya aprobado. |
| GET | `/invoices?status=&cut_id=&tutor_id=` | T (propias); A | Listado |
| GET | `/invoices/{id}` | T (propia); A | Detalle + historial de cargas y rechazos |
| GET | `/invoices/{id}/pdf` | T (propia); A | Descarga del PDF generado |
| POST | `/invoices/{id}/signed` | T (propia) | multipart `file` (PDF ≤ MAX_UPLOAD_MB) → FIRMADA_SUBIDA |
| GET | `/invoices/{id}/signed/{file_id}` | T (propia); A | Descarga de archivo firmado |
| POST | `/invoices/{id}/reject` | A | `{reason}` (10–500 caracteres) → RECHAZADA + notificación |
| POST | `/invoices/{id}/accept` | A | → APROBADA_PAGO |
| POST | `/invoices/{id}/mark-paid` | O | `{disbursement_date}` → PAGADA; clases → LIQUIDADA |

## notifications

| Método | Ruta | Rol | Descripción |
|--------|------|-----|-------------|
| GET | `/notifications?unread=true` | autenticado (propias) | Listado |
| GET | `/notifications/unread-count` | autenticado | `{count}` (la campana lo consulta vía HTMX cada 60 s) |
| POST | `/notifications/{id}/read` | autenticado (propia) | Marca leída |
| POST | `/notifications/read-all` | autenticado | Marca todas leídas |
| POST | `/notifications/send` | A | `{tutor_ids[], title, message}` → novedad manual (FR-032) |

## dashboard

| Método | Ruta | Rol | Descripción |
|--------|------|-----|-------------|
| GET | `/dashboard/summary?from=&to=` o `?cut_id=` o `?month=2026-11` | O | `{income: {packages_total, packages_paid, packages_pending, extra_charges_total}, expenses: {invoices_paid, invoices_pending}, active_alerts: [...], hours: {total, by_tutor: [...]}}` |

---

## Páginas HTML (vistas Jinja2 + HTMX)

Mismo control de acceso que la API. Mobile-first; textos en español.

| Ruta | Rol | Pantalla |
|------|-----|----------|
| `/login` | público | Inicio de sesión |
| `/` | autenticado | Redirige al inicio del rol |
| `/tutor/clases/nueva` | T | Registro rápido de clase (un formulario, cálculo en vivo) |
| `/tutor/clases` | T | Mis clases del corte con estado |
| `/tutor/cuentas` | T | Mis cuentas de cobro: descargar, subir firmada, estado |
| `/auditoria/cortes/{id}` | A | Auditoría por tutor con checks en línea y botón "Aprobar corte" |
| `/cuentas` | A | Cuentas de cobro por estado: revisar, rechazar, aceptar; (O) marcar pagada |
| `/clientes`, `/clientes/{id}` | O | Clientes, estudiantes, acudientes y paquetes |
| `/paquetes/alertas` | O, A | Alertas de deuda/renovación |
| `/usuarios` | O | Tutores y auxiliares |
| `/configuracion` | O | Parámetros con historial |
| `/dashboard` | O | Indicadores financieros |
| `/notificaciones` | autenticado | Bandeja completa (la campana está en la barra superior de todas las páginas) |
