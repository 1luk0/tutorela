# Data Model: Tutorela (Phase 1)

**Feature**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md) | **Research**: [research.md](./research.md)

Motor: MySQL 8.0.16+ · InnoDB · `utf8mb4` / `utf8mb4_0900_ai_ci` · `CHECK` constraints aplicados.
Convenciones: PK `id BIGINT UNSIGNED AUTO_INCREMENT`; tiempos `DATETIME(6)` en UTC; fechas de negocio
`DATE`; dinero `DECIMAL(12,2)`; duraciones en minutos enteros; `created_at`/`updated_at` en todas las
tablas (omitidos abajo por brevedad). Las FKs usan `ON DELETE RESTRICT` salvo que se indique lo
contrario: nada con historial financiero se borra físicamente.

## 1. Propiedad de tablas por módulo

Cada tabla tiene un único módulo dueño. Solo los repositorios de ese módulo la consultan o escriben;
los demás módulos acceden a sus datos a través del servicio del módulo dueño (Principio I).

| Módulo | Tablas |
|--------|--------|
| `users` | `users` |
| `settings` | `system_settings` |
| `clients_packages` | `clients`, `guardians`, `students`, `hour_packages`, `package_students`, `package_tutors`, `package_debt_settlements` |
| `sessions` | `sessions` |
| `billing_cuts` | `pay_cuts`, `cut_tutor_approvals`, `tutor_invoices`, `invoice_signed_files`, `sequences` |
| `notifications` | `notifications` |
| `core` (transversal) | `audit_log` |
| `auth`, `dashboard` | (sin tablas propias) |

## 2. Diagrama entidad-relación

```mermaid
erDiagram
    users ||--o{ sessions : "dicta (tutor)"
    users ||--o{ package_tutors : "asignado"
    users ||--o{ notifications : "recibe"
    users ||--o{ tutor_invoices : "cobra"
    users ||--o{ system_settings : "modifica"
    clients ||--o{ students : "responsable de"
    clients ||--o{ guardians : "tiene"
    guardians ||--o{ students : "autoriza (menores)"
    clients ||--o{ hour_packages : "compra"
    hour_packages ||--|{ package_students : "beneficia"
    students ||--o{ package_students : ""
    hour_packages ||--|{ package_tutors : ""
    hour_packages ||--o{ package_debt_settlements : "salda deuda"
    hour_packages ||--o{ sessions : "consume"
    pay_cuts ||--o{ sessions : "asignada a"
    pay_cuts ||--o{ cut_tutor_approvals : ""
    pay_cuts ||--o{ tutor_invoices : ""
    tutor_invoices ||--o{ sessions : "incluye"
    tutor_invoices ||--o{ invoice_signed_files : "historial de firmados"
```

## 3. Tablas

### 3.1 `users` (módulo `users`)

Usuarios con acceso al sistema: Dueña, Auxiliar Contable y Tutores. Clientes y estudiantes NO son usuarios.

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| role | ENUM('OWNER','ACCOUNTANT','TUTOR') | NOT NULL |
| full_name | VARCHAR(150) | NOT NULL |
| document_number | VARCHAR(20) | NOT NULL, UNIQUE (cédula) |
| email | VARCHAR(254) | NOT NULL, UNIQUE (normalizado a minúsculas) |
| phone | VARCHAR(20) | NOT NULL |
| password_hash | VARCHAR(255) | NOT NULL (Argon2id) |
| credentials_version | INT UNSIGNED | NOT NULL DEFAULT 1 (invalida JWT al cambiar) |
| must_change_password | BOOLEAN | NOT NULL DEFAULT TRUE |
| is_active | BOOLEAN | NOT NULL DEFAULT TRUE |
| last_login_at | DATETIME(6) | NULL |

Índices: `ix_users_role_active (role, is_active)`.
Reglas: solo OWNER crea/edita (FR-001); usuarios con movimientos no se borran, se desactivan (FR-008).

### 3.2 `system_settings` (módulo `settings`) — append-only

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| setting_key | VARCHAR(64) | NOT NULL |
| value | JSON | NOT NULL |
| valid_from | DATETIME(6) | NOT NULL |
| changed_by | BIGINT UNSIGNED | FK → users.id, NULL (NULL = valor inicial sembrado por la migración) |
| reason | VARCHAR(255) | NULL |

Índices: `UNIQUE uq_setting_key_valid_from (setting_key, valid_from)`.
Valor vigente en fecha *t*: fila con mayor `valid_from ≤ t` para la clave. Sin UPDATE ni DELETE
(FR-010). Claves iniciales (sembradas por migración con valores de ejemplo editables):

| setting_key | Tipo del valor | Uso |
|-------------|----------------|-----|
| `TUTOR_RATE_INDIVIDUAL` | decimal | Tarifa base del tutor por hora, clase individual |
| `TUTOR_RATE_GROUP` | decimal | Tarifa base del tutor por hora, clase grupal |
| `TRANSPORT_ALLOWANCE` | decimal | Auxilio de transporte por clase presencial |
| `MATERIALS_CAP_PER_HOUR` | decimal | Tope de materiales por hora |
| `CLIENT_RATE_INDIVIDUAL` | decimal | Tarifa de cobro por hora, paquete individual |
| `CLIENT_RATE_GROUP` | decimal | Tarifa de cobro por hora, paquete grupal |
| `EXTRA_HOUR_PRICE` | decimal | Precio fijo de hora extra individual (deudas) |
| `CUT_DAYS` | int[] | Días de corte, por defecto `[15, 30]` |
| `REGISTRATION_OFFSET_DAYS` | int | Días antes del corte que cierra el registro (1) |
| `APPROVAL_DEADLINE_OFFSET_DAYS` | int | Días después del corte para aprobar (0 = mismo día 23:59:59) |
| `MAX_UPLOAD_MB` | int | Tamaño máximo de PDF firmado (5) |

### 3.3 `clients` (módulo `clients_packages`)

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| full_name | VARCHAR(150) | NOT NULL |
| document_number | VARCHAR(20) | NULL, UNIQUE |
| phone | VARCHAR(20) | NOT NULL |
| email | VARCHAR(254) | NULL |
| notes | VARCHAR(500) | NULL |
| is_active | BOOLEAN | NOT NULL DEFAULT TRUE |

### 3.4 `guardians` — acudiente / representante legal

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| client_id | BIGINT UNSIGNED | FK → clients.id, NOT NULL |
| full_name | VARCHAR(150) | NOT NULL |
| document_type | ENUM('CC','CE','PA','TI','PPT') | NOT NULL |
| document_number | VARCHAR(20) | NOT NULL |
| relationship | VARCHAR(50) | NOT NULL (madre, padre, tutor legal…) |
| phone | VARCHAR(20) | NOT NULL |
| email | VARCHAR(254) | NOT NULL |

Índices: `UNIQUE (client_id, document_type, document_number)`.

### 3.5 `students`

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| client_id | BIGINT UNSIGNED | FK → clients.id, NOT NULL |
| guardian_id | BIGINT UNSIGNED | FK → guardians.id, NULL |
| full_name | VARCHAR(150) | NOT NULL |
| birth_date | DATE | NOT NULL |
| is_minor_at_registration | BOOLEAN | NOT NULL (calculado al registrar) |
| consent_date | DATE | NOT NULL (FR-004) |
| consent_support_path | VARCHAR(255) | NULL (ruta interna en `IFileStorage`, FR-005) |
| is_active | BOOLEAN | NOT NULL DEFAULT TRUE |

Restricciones: `CHECK (is_minor_at_registration = FALSE OR guardian_id IS NOT NULL)`;
`CHECK (consent_date <= CURRENT_DATE)` se valida en servicio (MySQL no permite funciones no
deterministas en CHECK). Regla de dominio en `Student.create(...)`: menor de 18 años ⇒ acudiente
obligatorio, y `guardian.client_id = student.client_id`.

### 3.6 `hour_packages`

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| client_id | BIGINT UNSIGNED | FK → clients.id, NOT NULL |
| package_type | ENUM('INDIVIDUAL','GROUP') | NOT NULL |
| purchased_minutes | INT UNSIGNED | NOT NULL, CHECK > 0 y múltiplo de 15 |
| balance_minutes | INT | NOT NULL (puede ser ≤ 0, FR-014) |
| applied_rate_per_hour | DECIMAL(12,2) | NOT NULL (snapshot de CLIENT_RATE_*) |
| total_value | DECIMAL(12,2) | NOT NULL (= horas × tarifa, FR-012) |
| payment_status | ENUM('PENDING','PAID') | NOT NULL DEFAULT 'PENDING' |
| paid_on | DATE | NULL, CHECK (payment_status='PAID') = (paid_on IS NOT NULL) |
| paid_marked_by | BIGINT UNSIGNED | FK → users.id, NULL |
| debt_alert_active | BOOLEAN | NOT NULL DEFAULT FALSE |
| status | ENUM('ACTIVE','CLOSED') | NOT NULL DEFAULT 'ACTIVE' |
| created_by | BIGINT UNSIGNED | FK → users.id, NOT NULL |
| version | INT UNSIGNED | NOT NULL (bloqueo optimista) |

Índices: `ix_pkg_client_status (client_id, status)`, `ix_pkg_alert (debt_alert_active)`.
Regla: `debt_alert_active = (balance_minutes <= 0 AND deuda no saldada)`; recalculada por
`HourPackage.consume()/restore()/settle_debt()`. Descuento con `SELECT … FOR UPDATE`.

### 3.7 `package_students` y `package_tutors`

| Tabla | Columnas | Restricciones |
|-------|----------|---------------|
| package_students | package_id, student_id | PK compuesta; FKs a hour_packages y students |
| package_tutors | package_id, tutor_id | PK compuesta; FKs a hour_packages y users (rol TUTOR, validado en servicio) |

Regla: INDIVIDUAL ⇒ exactamente 1 estudiante; GROUP ⇒ ≥ 2 (validado en `HourPackage`). Al menos 1 tutor.

### 3.8 `package_debt_settlements` (FR-015)

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| package_id | BIGINT UNSIGNED | FK → hour_packages.id (paquete con deuda), NOT NULL |
| method | ENUM('EXTRA_CHARGE','DEDUCT_FROM_NEW') | NOT NULL |
| minutes | INT UNSIGNED | NOT NULL, CHECK > 0 |
| target_package_id | BIGINT UNSIGNED | FK → hour_packages.id, NULL |
| unit_price_per_hour | DECIMAL(12,2) | NULL (snapshot de EXTRA_HOUR_PRICE) |
| amount | DECIMAL(12,2) | NULL |
| payment_status | ENUM('PENDING','PAID') | NULL |
| paid_on | DATE | NULL |
| decided_by | BIGINT UNSIGNED | FK → users.id, NOT NULL |
| decided_at | DATETIME(6) | NOT NULL |

`CHECK ((method='EXTRA_CHARGE' AND target_package_id IS NULL AND unit_price_per_hour IS NOT NULL AND
amount IS NOT NULL AND payment_status IS NOT NULL) OR (method='DEDUCT_FROM_NEW' AND target_package_id
IS NOT NULL AND unit_price_per_hour IS NULL AND amount IS NULL))`.

Efectos: EXTRA_CHARGE ⇒ `balance += minutes` en el paquete con deuda (queda en 0) y genera ingreso
pendiente. DEDUCT_FROM_NEW ⇒ paquete con deuda a 0 y `CLOSED`; paquete destino `balance -= minutes`.
`minutes` debe ser igual a `-balance_minutes` del paquete con deuda.

### 3.9 `sessions` (módulo `sessions`) — clases dictadas

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| tutor_id | BIGINT UNSIGNED | FK → users.id, NOT NULL |
| package_id | BIGINT UNSIGNED | FK → hour_packages.id, NOT NULL |
| cut_id | BIGINT UNSIGNED | FK → pay_cuts.id, NOT NULL (corte asignado actual) |
| original_cut_id | BIGINT UNSIGNED | FK → pay_cuts.id, NOT NULL (corte al registrarse) |
| session_date | DATE | NOT NULL (≤ hoy, validado en servicio) |
| duration_minutes | SMALLINT UNSIGNED | NOT NULL, CHECK BETWEEN 15 AND 480 AND MOD(…,15)=0 |
| modality | ENUM('IN_PERSON','VIRTUAL') | NOT NULL |
| materials_amount | DECIMAL(12,2) | NOT NULL DEFAULT 0, CHECK ≥ 0 |
| applied_hourly_rate | DECIMAL(12,2) | NOT NULL (snapshot TUTOR_RATE_* según tipo de paquete) |
| applied_transport | DECIMAL(12,2) | NOT NULL (snapshot; 0 si virtual) |
| applied_materials_cap_per_hour | DECIMAL(12,2) | NOT NULL (snapshot) |
| fee_amount | DECIMAL(12,2) | NOT NULL (= tarifa × horas) |
| total_amount | DECIMAL(12,2) | NOT NULL (= fee + transporte + materiales) |
| planning_verified | BOOLEAN | NOT NULL DEFAULT FALSE |
| planning_verified_by / _at | BIGINT / DATETIME(6) | NULL |
| feedback_verified | BOOLEAN | NOT NULL DEFAULT FALSE |
| feedback_verified_by / _at | BIGINT / DATETIME(6) | NULL |
| status | ENUM('PENDIENTE_AUDITORIA','APROBADA','APLAZADA','LIQUIDADA') | NOT NULL |
| invoice_id | BIGINT UNSIGNED | FK → tutor_invoices.id, NULL |
| deleted_at | DATETIME(6) | NULL (borrado lógico; restituye saldo) |
| version | INT UNSIGNED | NOT NULL (bloqueo optimista) |

Índices: `ix_sess_cut_tutor_status (cut_id, tutor_id, status)`, `ix_sess_package (package_id)`,
`ix_sess_tutor_date (tutor_id, session_date)`, `ix_sess_invoice (invoice_id)`.
Restricciones: `CHECK (materials_amount <= applied_materials_cap_per_hour * duration_minutes / 60)`;
`CHECK (status IN ('APROBADA','LIQUIDADA')) = (invoice_id IS NOT NULL)`.

### 3.10 `pay_cuts` (módulo `billing_cuts`)

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| period_start | DATE | NOT NULL, UNIQUE |
| period_end | DATE | NOT NULL, CHECK ≥ period_start |
| cut_date | DATE | NOT NULL |
| registration_deadline | DATE | NOT NULL |
| approval_deadline | DATETIME(6) | NOT NULL (UTC; calculada desde parámetros al crear el corte) |
| status | ENUM('OPEN','CLOSED') | NOT NULL DEFAULT 'OPEN' |
| reminder_sent_at | DATETIME(6) | NULL (idempotencia del recordatorio) |
| closed_at | DATETIME(6) | NULL |

Los cortes se crean por adelantado (actual + siguiente) con `CutCalendar` y los parámetros vigentes.

### 3.11 `cut_tutor_approvals`

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| cut_id | BIGINT UNSIGNED | FK → pay_cuts.id, NOT NULL |
| tutor_id | BIGINT UNSIGNED | FK → users.id, NOT NULL |
| approved_by | BIGINT UNSIGNED | FK → users.id, NOT NULL |
| approved_at | DATETIME(6) | NOT NULL (≤ approval_deadline) |
| approved_sessions | SMALLINT UNSIGNED | NOT NULL |
| deferred_sessions | SMALLINT UNSIGNED | NOT NULL |

Índices: `UNIQUE (cut_id, tutor_id)` — un corte por tutor se aprueba una sola vez.

### 3.12 `tutor_invoices` — cuentas de cobro

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| number | VARCHAR(20) | NOT NULL, UNIQUE (formato `CC-AAAA-NNNNNN`) |
| cut_id | BIGINT UNSIGNED | FK → pay_cuts.id, NOT NULL |
| tutor_id | BIGINT UNSIGNED | FK → users.id, NOT NULL |
| tutor_full_name | VARCHAR(150) | NOT NULL (snapshot) |
| tutor_document_number | VARCHAR(20) | NOT NULL (snapshot) |
| fees_subtotal | DECIMAL(12,2) | NOT NULL |
| transport_subtotal | DECIMAL(12,2) | NOT NULL |
| materials_subtotal | DECIMAL(12,2) | NOT NULL |
| total | DECIMAL(12,2) | NOT NULL, CHECK = suma de subtotales |
| status | ENUM('GENERADA','FIRMADA_SUBIDA','RECHAZADA','APROBADA_PAGO','PAGADA') | NOT NULL |
| generated_pdf_path | VARCHAR(255) | NOT NULL |
| approved_by / approved_at | BIGINT / DATETIME(6) | NULL |
| paid_by | BIGINT UNSIGNED | FK → users.id, NULL |
| disbursement_date | DATE | NULL, CHECK (status='PAGADA') = (disbursement_date IS NOT NULL) |
| paid_marked_at | DATETIME(6) | NULL |
| version | INT UNSIGNED | NOT NULL |

Índices: `UNIQUE (cut_id, tutor_id)`, `ix_inv_status (status)`, `ix_inv_tutor (tutor_id, cut_id)`.

### 3.13 `invoice_signed_files` — historial de cargas (FR-037)

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| invoice_id | BIGINT UNSIGNED | FK → tutor_invoices.id, NOT NULL |
| storage_path | VARCHAR(255) | NOT NULL |
| original_filename | VARCHAR(255) | NOT NULL (solo informativo) |
| size_bytes | INT UNSIGNED | NOT NULL |
| sha256 | CHAR(64) | NOT NULL |
| uploaded_by / uploaded_at | BIGINT / DATETIME(6) | NOT NULL |
| review_status | ENUM('PENDING','ACCEPTED','REJECTED') | NOT NULL DEFAULT 'PENDING' |
| rejection_reason | VARCHAR(500) | NULL, CHECK (review_status='REJECTED') = (rejection_reason IS NOT NULL) |
| reviewed_by / reviewed_at | BIGINT / DATETIME(6) | NULL |

### 3.14 `sequences`

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| name | VARCHAR(50) | PK (p. ej. `invoice-2026`) |
| next_value | INT UNSIGNED | NOT NULL |

Lectura con `SELECT … FOR UPDATE` dentro de la transacción de generación de la cuenta de cobro.

### 3.15 `notifications` (módulo `notifications`)

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| recipient_id | BIGINT UNSIGNED | FK → users.id, NOT NULL |
| type | ENUM('REGISTRATION_REMINDER','MANUAL_NOTICE','SESSION_CORRECTED','INVOICE_GENERATED','INVOICE_REJECTED','INVOICE_PAID','DEBT_ALERT') | NOT NULL |
| title | VARCHAR(120) | NOT NULL |
| message | VARCHAR(1000) | NOT NULL |
| link_path | VARCHAR(255) | NULL (ruta interna relativa) |
| is_read | BOOLEAN | NOT NULL DEFAULT FALSE |
| read_at | DATETIME(6) | NULL |
| created_by | BIGINT UNSIGNED | FK → users.id, NULL (NULL = sistema) |

Índices: `ix_notif_recipient (recipient_id, is_read, created_at DESC)`.

### 3.16 `audit_log` (`core`)

| Columna | Tipo | Restricciones |
|---------|------|---------------|
| id | BIGINT UNSIGNED | PK |
| actor_id | BIGINT UNSIGNED | FK → users.id, NULL (NULL = sistema) |
| action | VARCHAR(64) | NOT NULL (p. ej. `SESSION_CORRECTED`, `SETTING_CHANGED`, `INVOICE_PAID`) |
| entity_type | VARCHAR(64) | NOT NULL |
| entity_id | BIGINT UNSIGNED | NOT NULL |
| before_data | JSON | NULL |
| after_data | JSON | NULL |
| reason | VARCHAR(500) | NULL (obligatorio en correcciones, FR-021) |
| ip_address | VARCHAR(45) | NULL |
| created_at | DATETIME(6) | NOT NULL |

Índices: `ix_audit_entity (entity_type, entity_id)`, `ix_audit_actor (actor_id, created_at)`.
Append-only (FR-043).

## 4. Máquinas de estado

### 4.1 Clase (`Session.status`)

```mermaid
stateDiagram-v2
    [*] --> PENDIENTE_AUDITORIA : register()
    PENDIENTE_AUDITORIA --> APROBADA : approve() [ambos checks, corte aprobado ≤ fecha máx.]
    PENDIENTE_AUDITORIA --> APLAZADA : defer(next_cut) [corte aprobado sin ambos checks o vence fecha máx.]
    APLAZADA --> APROBADA : approve() [en el corte siguiente]
    APLAZADA --> APLAZADA : defer(next_cut) [vuelve a vencer]
    APROBADA --> LIQUIDADA : settle() [cuenta de cobro PAGADA]
    PENDIENTE_AUDITORIA --> [*] : delete() [solo tutor ≤ plazo y sin checks, o auditor con motivo]
    LIQUIDADA --> [*]
```

| Método | Desde | Hacia | Guardas / efectos |
|--------|-------|-------|-------------------|
| `register()` | — | PENDIENTE_AUDITORIA | Valida fecha ≤ hoy, duración, paquete asignado y activo, tope de materiales; calcula montos con snapshot; asigna corte (siguiente si pasó el plazo, FR-024). |
| `edit(by, reason?)` | PENDIENTE_AUDITORIA, APLAZADA | (igual) | Tutor: sin checks y ≤ plazo. Auditor: motivo obligatorio + audit_log + notificación (FR-021). Recalcula montos y saldo. |
| `set_check(kind, value, by)` | PENDIENTE_AUDITORIA, APLAZADA | (igual) | Solo ACCOUNTANT/OWNER; corte abierto. |
| `approve(invoice_id)` | PENDIENTE_AUDITORIA, APLAZADA | APROBADA | `planning_verified ∧ feedback_verified`; ahora ≤ `approval_deadline` del corte. |
| `defer(next_cut)` | PENDIENTE_AUDITORIA, APLAZADA | APLAZADA | Cambia `cut_id` al siguiente corte; conserva checks. |
| `settle()` | APROBADA | LIQUIDADA | Disparado cuando la cuenta de cobro pasa a PAGADA. |
| `delete(by, reason?)` | PENDIENTE_AUDITORIA, APLAZADA | (borrado lógico) | Restituye minutos al paquete (FR-013). |

Cualquier transición no listada lanza `InvalidStateTransition` (excepción de dominio → HTTP 409).
APROBADA y LIQUIDADA son inmutables (FR-029).

### 4.2 Cuenta de cobro (`TutorInvoice.status`)

```mermaid
stateDiagram-v2
    [*] --> GENERADA : generate() [aprobación de corte con ≥1 clase aprobada]
    GENERADA --> FIRMADA_SUBIDA : upload_signed(file)
    RECHAZADA --> FIRMADA_SUBIDA : upload_signed(file)
    FIRMADA_SUBIDA --> RECHAZADA : reject(reason)
    FIRMADA_SUBIDA --> APROBADA_PAGO : accept()
    APROBADA_PAGO --> PAGADA : mark_paid(disbursement_date) [solo OWNER]
    PAGADA --> [*]
```

| Método | Desde | Hacia | Guardas / efectos |
|--------|-------|-------|-------------------|
| `generate()` | — | GENERADA | Consecutivo único, snapshot del tutor, subtotales; PDF vía `IPdfGenerator` → `IFileStorage`; notificación INVOICE_GENERATED. |
| `upload_signed(file)` | GENERADA, RECHAZADA | FIRMADA_SUBIDA | Solo el tutor dueño; PDF válido ≤ MAX_UPLOAD_MB; nueva fila en `invoice_signed_files`. |
| `reject(reason)` | FIRMADA_SUBIDA | RECHAZADA | ACCOUNTANT/OWNER; motivo 10–500 caracteres; notificación INVOICE_REJECTED. |
| `accept()` | FIRMADA_SUBIDA | APROBADA_PAGO | ACCOUNTANT/OWNER. |
| `mark_paid(date)` | APROBADA_PAGO | PAGADA | Solo OWNER (FR-038); `disbursement_date ≤ hoy`; clases → LIQUIDADA; notificación INVOICE_PAID. |

> Estados y etiquetas según el Glosario de estados de la especificación: `APROBADA_PAGO` separa la
> aceptación del archivo firmado (Auxiliar o Dueña) del pago (solo Dueña), según FR-036.

### 4.3 Paquete de horas

`ACTIVE` → `CLOSED` (manual por OWNER, o automático al saldar deuda con DEDUCT_FROM_NEW).
Alerta: `debt_alert_active` se activa cuando `balance_minutes ≤ 0` tras `consume()` y se desactiva
con `settle_debt()` o cuando una restitución/ajuste deja el saldo > 0.

### 4.4 Corte quincenal

`OPEN` → `CLOSED` cuando vence `approval_deadline` (job idempotente): todas las clases no aprobadas se
difieren al siguiente corte (que se crea si no existe).

## 5. Fórmulas de cálculo (FR-018, FR-019, FR-012)

```text
horas            = duration_minutes / 60
fee_amount       = applied_hourly_rate × horas            (tarifa individual o grupal según paquete)
applied_transport= TRANSPORT_ALLOWANCE si modality = IN_PERSON, si no 0
tope_materiales  = MATERIALS_CAP_PER_HOUR × horas         → rechazo si materials_amount > tope
total_amount     = fee_amount + applied_transport + materials_amount
valor_paquete    = (purchased_minutes / 60) × CLIENT_RATE_{INDIVIDUAL|GROUP}
cargo_extra      = (minutos_deuda / 60) × EXTRA_HOUR_PRICE
```

Redondeo: `Decimal.quantize(Decimal("0.01"), ROUND_HALF_UP)`; presentación en COP sin decimales.
