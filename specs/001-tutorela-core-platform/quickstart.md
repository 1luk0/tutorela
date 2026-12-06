# Quickstart y guía de validación — Tutorela

**Feature**: [spec.md](./spec.md) · **Plan**: [plan.md](./plan.md) · **API**: [contracts/rest-api.md](./contracts/rest-api.md) · **Datos**: [data-model.md](./data-model.md)

Esta guía sirve para levantar el proyecto y comprobar de punta a punta que las historias de usuario
funcionan. No contiene código de implementación.

## 1. Prerrequisitos

- Python 3.11 o superior
- MySQL 8.0.16 o superior (local o `docker run --name tutorela-mysql -e MYSQL_ROOT_PASSWORD=... -p 3306:3306 -d mysql:8.0`)
- Binario standalone de Tailwind CSS v3 (solo para recompilar estilos; `app/static/css/output.css` ya viene compilado)
- Git

## 2. Puesta en marcha

```bash
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1    ·    Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt

# Base de datos (utf8mb4)
mysql -u root -p -e "CREATE DATABASE tutorela CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
mysql -u root -p -e "CREATE DATABASE tutorela_test CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"

cp .env.example .env        # completar SECRET_KEY y DB_HOST/DB_USER/DB_PASSWORD/DB_NAME
python -m alembic upgrade head        # crea tablas y siembra parámetros iniciales
python -m app.cli create-owner --email duena@example.com --name "Dueña Demo" --document 1000000000
python -m uvicorn app.main:create_app --factory --reload
```

> **Windows:** los comandos usan `python -m …` porque Smart App Control / Control de
> aplicaciones puede bloquear los lanzadores `.exe` de `.venv\Scripts` (`uvicorn.exe`,
> `pytest.exe`, `alembic.exe`…). Si `Activate.ps1` también falla, use la ruta completa:
> `.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload`.

Abrir `http://localhost:8000/login`. La documentación interactiva de la API está en `/docs` solo en
entorno de desarrollo.

## 3. Pruebas automáticas

```bash
python -m pytest tests/unit                       # dominio y servicios con repositorios falsos (sin BD)
python -m pytest tests/integration                # restricciones de BD (SQLite o MySQL) y concurrencia (solo MySQL: TEST_DATABASE_URL)
python -m pytest tests/api                        # permisos, validaciones y flujos HTTP
python -m pytest --cov=app --cov-report=term-missing
python -m ruff check .
python -m mypy app
python -c "import sys; from importlinter.cli import lint_imports_command; sys.exit(lint_imports_command())"   # fronteras entre módulos (import-linter)
```

Resultado esperado: todas las pruebas en verde, cobertura ≥ 90% en los servicios críticos y
`lint-imports` sin contratos rotos.

## 4. Datos de validación

Como Dueña, en `/configuracion`, fijar:

| Parámetro | Valor |
|-----------|-------|
| Tarifa tutor individual / grupal | $30.000 / $35.000 |
| Auxilio de transporte | $10.000 |
| Tope de materiales por hora | $5.000 |
| Tarifa cobro paquete individual / grupal | $60.000 / $45.000 |
| Precio hora extra | $40.000 |
| Días de corte | 15, 30 · registro 1 día antes · aprobación mismo día |

## 5. Escenarios de validación de punta a punta

Cada escenario corresponde a una historia de usuario de la especificación.

| # | Historia | Pasos | Resultado esperado |
|---|----------|-------|--------------------|
| V1 | US1 Usuarios | La Dueña crea el tutor "Ana" y el auxiliar "Luis"; registra al cliente "Familia Pérez" con el estudiante menor "Tomás" **sin** acudiente. | El estudiante es rechazado con "Los estudiantes menores de edad requieren los datos del acudiente". Tras crear el acudiente, se guarda. |
| V2 | US1 Permisos | Luis intenta `POST /api/v1/users`. Ana intenta abrir `/dashboard`. | 403 en ambos casos. No existe ruta de auto-registro. |
| V3 | US3 Paquete | La Dueña crea un paquete INDIVIDUAL de 4 h para Tomás, asignado a Ana. | Valor $240.000; saldo 4 h; estado de pago Pendiente. |
| V4 | US2 Registro | Ana, desde un celular (o DevTools en 375 px), registra una clase presencial de 2 h con $8.000 en materiales. | Total $78.000; saldo 2 h; registro en menos de 1 minuto. |
| V5 | US2 Tope | Ana intenta registrar 2 h con $12.000 en materiales. | Rechazo: máximo permitido $10.000. |
| V6 | US3 Alerta | Ana registra otra clase de 3 h. | Clase guardada; saldo −1 h; alerta visible en `/paquetes/alertas`. |
| V7 | US3 Deuda | La Dueña salda la deuda con EXTRA_CHARGE. | Cargo extra $40.000 Pendiente; saldo 0; alerta desactivada. |
| V8 | US4 Auditoría | Luis marca ambos checks en la primera clase y solo "Planeación" en la segunda; aprueba el corte de Ana. | 1 clase APROBADA, 1 APLAZADA (aparece en el corte siguiente); se genera la cuenta de cobro `CC-2026-000001` por $78.000. |
| V9 | US4 Fecha máx. | Con reloj simulado posterior a la fecha máxima de aprobación, intentar aprobar. | 400 `APPROVAL_DEADLINE_PASSED`; el job de cierre traslada las clases pendientes al corte siguiente. |
| V10 | US6 Cuenta | Ana descarga el PDF, sube un PDF firmado; Luis lo rechaza con motivo; Ana sube otro; Luis acepta; la Dueña marca Pagada con fecha. | Estados GENERADA → FIRMADA_SUBIDA → RECHAZADA → FIRMADA_SUBIDA → APROBADA_PAGO → PAGADA; Ana recibe notificaciones de generación, rechazo y pago; las clases pasan a LIQUIDADA. |
| V11 | US6 Permisos | Luis intenta marcar Pagada; otro tutor intenta descargar la cuenta de Ana; Ana sube un `.docx` renombrado a `.pdf`. | 403, 403/404 y 415 respectivamente. |
| V12 | US5 Campana | Con reloj en el día 14 y un tutor activo sin clases, ejecutar `python -m app.cli run-daily-jobs`. | El tutor tiene un recordatorio; ejecutarlo de nuevo no lo duplica. |
| V13 | US7 Dashboard | La Dueña abre `/dashboard` para el mes actual. | Ingresos $240.000 + cargo extra $40.000; egreso pagado $78.000; 0 alertas activas; horas dictadas por tutor. |
| V14 | Parámetros | La Dueña cambia la tarifa individual del tutor a $32.000. | Las clases anteriores conservan $30.000; el historial muestra ambos valores con fecha y usuario. |
