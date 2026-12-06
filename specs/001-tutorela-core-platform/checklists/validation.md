# Validación de punta a punta: Tutorela

**Guía**: [quickstart.md](../quickstart.md) §5 · **Fecha**: 2026-12-06 · **Rama**: `001-tutorela-core-platform`

Hay dos niveles de verificación:

1. **Automatizada (hecha).** Cada escenario tiene pruebas que reproducen su flujo y su resultado
   esperado sobre la app completa (FastAPI + BD) o sobre los servicios. Resultado de la corrida:
   `pytest`: 254 pruebas aprobadas y 3 omitidas (concurrencia en MySQL, que requiere
   `TEST_DATABASE_URL`). Además, `ruff`, `mypy app` y `lint-imports` terminan sin errores.
2. **Manual en dispositivo (pendiente).** Se recorre cada escenario en el navegador, en celular
   (360–375 px) y en escritorio, contra MySQL 8. Marque la casilla al confirmarlo.

| ID | Escenario | Cobertura automatizada | Manual celular | Manual escritorio |
|----|-----------|------------------------|:--------------:|:-----------------:|
| V1 | Menor sin acudiente rechazado; con acudiente se guarda | `tests/api/test_us1_users.py::test_minor_without_guardian_rejected`, `tests/unit/clients_packages/test_student_service.py` | [ ] | [ ] |
| V2 | 403 para el Auxiliar al crear usuarios y para el Tutor en `/dashboard`; sin auto-registro | `test_us1_users.py::test_accountant_forbidden_to_create_users`, `::test_tutor_forbidden_on_clients_and_dashboard`, `::test_no_self_registration_route`, `tests/api/test_route_permissions.py` | [ ] | [ ] |
| V3 | Paquete individual de 4 h = $240.000 | `tests/unit/clients_packages/test_package_service.py::test_value_uses_current_rate_by_type`, `tests/api/test_us3_packages.py` | [ ] | [ ] |
| V4 | Clase presencial de 2 h + $8.000 = $78.000; saldo de 2 h | `tests/api/test_us2_sessions.py::test_register_returns_total_cut_and_balance` | [ ] (tiempo < 1 min) | [ ] |
| V5 | Tope de materiales: rechazo con "$10.000" | `test_us2_sessions.py::test_materials_cap_exceeded` | [ ] | [ ] |
| V6 | El saldo negativo no bloquea; se activa la alerta | `test_us2_sessions.py::test_negative_balance_does_not_block`, `test_us3_packages.py::test_settle_and_mark_paid` | [ ] | [ ] |
| V7 | Cargo extra de $40.000; saldo en 0 y alerta desactivada | `test_us3_packages.py::test_settle_and_mark_paid`, `tests/unit/clients_packages/test_hour_package.py` | [ ] | [ ] |
| V8 | 1 clase APROBADA y 1 APLAZADA; cuenta `CC-2026-000001` | `tests/api/test_us4_cuts.py::test_owner_can_audit_and_approval_response`, `tests/unit/sessions/test_session_audit.py` | [ ] | [ ] |
| V9 | `APPROVAL_DEADLINE_PASSED`; el cierre traslada las clases pendientes | `test_us4_cuts.py::test_approval_after_deadline`, `tests/unit/billing_cuts/test_cut_service.py::test_close_expired_*` | — | [ ] |
| V10 | Ciclo GENERADA → … → PAGADA, con notificaciones; clases LIQUIDADA | `tests/api/test_us6_invoices.py::test_invoice_lifecycle_and_permissions` | [ ] | [ ] |
| V11 | 403 al Auxiliar al marcar Pagada; otro tutor 403/404; `.docx` 415 | `test_us6_invoices.py::test_invoice_lifecycle_and_permissions` | [ ] | [ ] |
| V12 | Recordatorio el día 14; no se duplica | `tests/unit/notifications/test_notifications.py::test_reminder_only_on_deadline_day_and_idempotent` | — | [ ] |
| V13 | Indicadores del dashboard del mes | `tests/api/test_us7_dashboard.py`, `tests/unit/dashboard/test_dashboard_service.py` | [ ] | [ ] |
| V14 | Cambio de tarifa con historial; las clases previas conservan su valor | `tests/unit/settings/test_settings_service.py::test_history_ordered_newest_first`, `tests/unit/sessions/test_session_service.py::test_rate_change_keeps_previous_sessions_snapshot` | [ ] | [ ] |

## Comprobaciones transversales automatizadas

- [x] Todas las páginas HTML se renderizan sin error para la Dueña, el Auxiliar y el Tutor
  (`tests/api/test_pages_smoke.py`).
- [x] Toda ruta no pública exige sesión y permiso (`tests/api/test_route_permissions.py`).
- [x] CSRF en formularios y API (`tests/api/test_csrf_forms.py`).
- [x] Los CHECK y UNIQUE de la BD rechazan datos inválidos (`tests/integration/test_db_constraints.py`).
- [x] Las migraciones 0001–0005 crean todas las tablas y columnas del ORM
  (`tests/architecture/test_migrations.py`).
- [x] Los logs no contienen correos, documentos ni contraseñas (`tests/unit/core/test_logging.py`).
- [ ] Concurrencia en MySQL: saldo de paquete y consecutivo de cuentas
  (`tests/integration/test_package_consume_lock.py`, `test_invoice_sequence.py`). Requiere
  `TEST_DATABASE_URL`.

## Observaciones

- Pendiente: la corrida manual en dispositivo y la corrida de integración contra MySQL 8.
