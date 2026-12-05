# Feature Specification: Tutorela — Plataforma de Gestión y Liquidación Quincenal de Tutorías

**Feature Branch**: `001-tutorela-core-platform`

**Created**: 2026-12-05

**Status**: Draft

**Input**: User description: "Genera la especificación funcional completa de Tutorela para gestionar la
operación académica, administrativa y la liquidación quincenal de una empresa de tutorías personalizadas
(26 tutores y más de 60 clientes): gestión de usuarios y roles, paquetes de horas y control de saldo,
registro de sesiones y cálculo de honorarios, cortes quincenales con auditoría externa y notificaciones
internas, cuenta de cobro en PDF con firma y desembolso, y dashboard financiero para la Dueña."

## Clarifications

### Session 2026-12-05

- Q: ¿Hasta cuándo pueden el Auxiliar o la Dueña marcar los checks y aprobar una clase para que entre
  en la cuenta de cobro de la quincena actual? → A: Hasta la fecha máxima de aprobación de cada
  quincena, que es un parámetro configurable por la Dueña (no un valor fijo).
- Q: ¿Los Clientes deben tener una cuenta para entrar a Tutorela o solo se registran como datos que
  administra la Dueña? → A: No tienen acceso; son solo registros administrados por la Dueña.
- Q: En un paquete grupal, ¿cuánto se le paga al tutor por cada hora de clase? → A: Una tarifa base
  grupal propia, definida como parámetro ajustable en el tiempo, con registro histórico de cada cambio.
- Q: ¿Quién puede corregir una clase después del plazo de registro? → A: El tutor edita hasta el
  plazo (si no tiene checks); después solo el Auxiliar o la Dueña, antes de aprobarla y con motivo
  obligatorio registrado.
- Q: ¿Qué pasa con las horas de deuda de un paquete con saldo negativo? → A: La Dueña decide caso por
  caso: cobrarlas como clases individuales extra a precio fijo (parámetro) agregadas al paquete
  anterior, o descontarlas del paquete nuevo.

## Roles del sistema

| Rol | Descripción |
|-----|-------------|
| **Dueña/Administradora** | Control total. Crea todas las cuentas, configura parámetros y paquetes, marca pagos. Hereda todos los permisos del Auxiliar Contable. |
| **Auxiliar Contable** | Audita sesiones, aprueba cortes, revisa cuentas de cobro firmadas y envía notificaciones a tutores. |
| **Tutor** | Registra sus clases, descarga, firma y sube su cuenta de cobro, y consulta el estado de su pago. |

Los **Clientes** (acudientes o estudiantes adultos responsables de pago) y sus **Estudiantes** NO son
usuarios del sistema: no inician sesión. Son registros que administra la Dueña.

## Glosario de estados

Etiqueta visible en la interfaz (español) y código canónico usado en todo el sistema.

**Clase**

| Etiqueta | Código | Significado |
|----------|--------|-------------|
| Pendiente de auditoría | `PENDIENTE_AUDITORIA` | Registrada por el tutor; esperando checks y aprobación del corte. |
| Aprobada | `APROBADA` | Tiene ambos checks, se aprobó el corte y está incluida en una cuenta de cobro aún no pagada. |
| Aplazada | `APLAZADA` | No se aprobó en su corte; pasó automáticamente al corte siguiente. |
| Liquidada | `LIQUIDADA` | La cuenta de cobro que la incluye fue marcada como pagada. |

**Cuenta de cobro**

| Etiqueta | Código | Significado |
|----------|--------|-------------|
| Generada | `GENERADA` | PDF creado; pendiente de que el tutor lo firme y lo suba. |
| Firmada subida | `FIRMADA_SUBIDA` | El tutor subió el PDF firmado; en revisión del Auxiliar o la Dueña. |
| Rechazada | `RECHAZADA` | El archivo firmado tiene errores; el tutor debe subirlo de nuevo. |
| Aprobada para pago | `APROBADA_PAGO` | El archivo firmado fue aceptado; pendiente de la transferencia externa. |
| Pagada | `PAGADA` | La Dueña registró el desembolso con su fecha. |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Gestión de usuarios, roles y consentimiento de datos (Priority: P1)

La Dueña crea y administra las cuentas de Tutores (nombre completo, cédula, correo, teléfono, estado
activo/inactivo) y Auxiliares Contables, y registra a los Clientes con sus Estudiantes (sin acceso al
sistema). Para cada estudiante registra la
fecha de autorización de tratamiento de datos y, si es menor de edad, los datos del acudiente que otorga
el consentimiento, pudiendo adjuntar opcionalmente el soporte de la autorización. No existe registro
público: solo la Dueña da acceso al sistema.

**Why this priority**: sin usuarios y estudiantes registrados (y en cumplimiento legal) no puede operar
ningún otro flujo. Es la base del MVP.

**Independent Test**: la Dueña crea un tutor y un auxiliar y registra un cliente con un estudiante
menor; el tutor y el auxiliar inician sesión y solo ven las opciones de su rol; un intento de registrar un menor sin acudiente
es rechazado.

**Acceptance Scenarios**:

1. **Given** la Dueña ha iniciado sesión, **When** crea un tutor con nombre, cédula, correo y teléfono
   válidos, **Then** la cuenta queda activa y el tutor recibe sus credenciales de acceso.
2. **Given** la Dueña registra un estudiante con fecha de nacimiento que lo hace menor de edad,
   **When** intenta guardar sin datos del acudiente o sin fecha de autorización, **Then** el sistema
   rechaza el registro con un mensaje en español que indica exactamente qué campos faltan.
3. **Given** un tutor marcado como inactivo, **When** intenta iniciar sesión, **Then** el acceso es
   denegado y su historial (sesiones, cuentas de cobro) se conserva intacto.
4. **Given** un Auxiliar Contable autenticado, **When** intenta crear o editar cuentas de usuario,
   **Then** la operación es denegada.
5. **Given** la Dueña autenticada, **When** accede a cualquier función del Auxiliar Contable (auditar,
   aprobar cortes, revisar cuentas de cobro), **Then** puede ejecutarla sin configuración adicional.
6. **Given** una persona sin cuenta, **When** visita la plataforma, **Then** no encuentra ninguna opción
   de auto-registro.

---

### User Story 2 - Registro rápido de clases por el tutor con cálculo automático de honorarios (Priority: P1)

El tutor registra desde su celular o computador cada clase dictada: fecha, paquete/estudiante,
duración, modalidad (presencial o virtual) y, opcionalmente, gastos de materiales didácticos. El sistema
calcula de inmediato el valor a pagar: tarifa base por hora (única para todos los tutores) × duración,
más auxilio de transporte fijo si fue presencial, más materiales reportados, validando que los materiales
no superen el tope permitido por hora de clase.

**Why this priority**: es la operación más frecuente del negocio y la fuente de todos los datos de
liquidación y consumo de paquetes.

**Independent Test**: con parámetros configurados y un paquete asignado, un tutor registra una clase
presencial de 2 horas con materiales y ve el valor calculado correcto; una clase con materiales por encima
del tope es rechazada.

**Acceptance Scenarios**:

1. **Given** tarifa base individual de $30.000/hora, transporte de $10.000 y tope de materiales de $5.000/hora,
   **When** el tutor registra una clase presencial de 2 horas con $8.000 de materiales, **Then** el valor
   calculado es $78.000 ($60.000 + $10.000 + $8.000).
2. **Given** los mismos parámetros, **When** el tutor registra una clase virtual de 1,5 horas sin
   materiales, **Then** el valor calculado es $45.000 y no se suma transporte.
3. **Given** un tope de materiales de $5.000/hora, **When** el tutor reporta $12.000 en materiales para
   una clase de 2 horas, **Then** el sistema rechaza el registro e informa que el máximo permitido es
   $10.000.
4. **Given** un tutor autenticado en un celular, **When** abre el formulario de registro, **Then** solo
   ve los paquetes/estudiantes que tiene asignados y puede completar el registro sin desplazamiento
   horizontal.
5. **Given** una clase registrada aún no verificada, **When** el tutor la corrige o elimina antes del
   plazo de registro del corte, **Then** el cambio se aplica y el saldo del paquete se recalcula.
6. **Given** la Dueña cambia la tarifa base, **When** se consultan clases registradas antes del cambio,
   **Then** conservan el valor calculado con la tarifa vigente al momento de su registro.

---

### User Story 3 - Paquetes de horas prepagados y alertas de deuda/renovación (Priority: P2)

La Dueña crea paquetes de horas para un cliente, individuales (un estudiante) o grupales (varios
estudiantes que comparten las horas), con tarifa de cobro por hora diferenciada según el tipo, y asigna
los tutores que pueden dictar clases sobre él. Cada clase registrada descuenta automáticamente su
duración del saldo. Si el saldo llega a cero o queda negativo, la clase se registra igualmente y se activa
una "Alerta de Deuda / Renovación" visible en el panel administrativo.

**Why this priority**: controla el ingreso del negocio y evita dictar horas no cobradas; depende de que
existan usuarios (P1) y se alimenta del registro de clases (P1).

**Independent Test**: crear un paquete individual de 4 horas, registrar clases por 5 horas y comprobar que
el saldo queda en −1 hora, la última clase quedó registrada y aparece la alerta en el panel.

**Acceptance Scenarios**:

1. **Given** tarifas de cobro configuradas (individual y grupal), **When** la Dueña crea un paquete
   grupal de 10 horas para tres estudiantes, **Then** el valor del paquete se calcula con la tarifa grupal
   vigente y las tres personas comparten el mismo saldo.
2. **Given** un paquete con 1 hora de saldo, **When** un tutor registra una clase de 2 horas, **Then** la
   clase se guarda, el saldo queda en −1 hora y se activa la Alerta de Deuda / Renovación.
3. **Given** un paquete con 2 horas de saldo, **When** se registra una clase de 2 horas, **Then** el saldo
   queda en 0 y se activa la alerta.
4. **Given** un paquete con saldo de −2 horas y alerta activa, **When** la Dueña crea un paquete nuevo
   de 10 horas y elige descontar la deuda, **Then** el paquete nuevo queda con 8 horas disponibles, el
   anterior queda saldado y la alerta se desactiva.
5. **Given** un paquete con saldo de −2 horas y un precio fijo de hora extra individual de $40.000,
   **When** la Dueña elige cobrar la deuda como clases extra, **Then** se agrega al paquete anterior un
   cargo extra de $80.000 con estado de pago "Pendiente", el saldo queda en 0 horas y la alerta se
   desactiva.
6. **Given** un paquete creado, **When** la Dueña marca manualmente que el cliente realizó el pago por
   transferencia externa, **Then** el paquete queda como "Pagado" con la fecha registrada.

---

### User Story 4 - Corte quincenal: auditoría externa, aprobación y aplazamiento (Priority: P2)

Los cortes se realizan los días 15 y 30 de cada mes. Los tutores pueden registrar clases hasta el día
anterior al corte (14 y 29). El Auxiliar Contable (o la Dueña) audita las clases del periodo y marca, por
cada una, "Planeación verificada" y "Feedback verificado", confirmando que se cumplieron fuera del
sistema. Al aprobar el corte de un tutor, las clases con ambos checks entran en la cuenta de cobro de la
quincena; las que no los tengan quedan "Aplazadas" y pasan automáticamente al siguiente corte.

**Why this priority**: es la regla central de la liquidación y la condición bloqueante para pagar
honorarios (Principio VII de la constitución).

**Independent Test**: en un corte con 3 clases de un tutor, marcar ambos checks en 2 y solo uno en la
tercera; aprobar el corte y comprobar que 2 clases quedan liquidadas y la tercera aparece en el siguiente
corte como aplazada.

**Acceptance Scenarios**:

1. **Given** el corte del día 15, **When** el auxiliar abre la auditoría, **Then** ve agrupadas por tutor
   todas las clases del periodo más las aplazadas de cortes anteriores, con el estado de cada check.
2. **Given** una clase con ambos checks marcados, **When** el auxiliar aprueba el corte del tutor antes
   de la fecha máxima de aprobación de la quincena, **Then** la clase queda "Aprobada" e incluida en la cuenta de cobro de esa
   quincena.
3. **Given** una clase con solo "Planeación verificada", **When** se aprueba el corte del tutor, **Then**
   la clase queda "Aplazada" y aparece automáticamente en el siguiente corte.
4. **Given** que venció la fecha máxima de aprobación sin aprobar el corte de un tutor, **When** se abre el
   siguiente periodo, **Then** todas sus clases no aprobadas pasan al siguiente corte como aplazadas.
5. **Given** una clase aprobada e incluida en una cuenta de cobro, **When** un tutor o auxiliar intenta
   modificarla, **Then** la modificación es bloqueada.
6. **Given** un tutor intenta registrar una clase después del día 14 (o 29), **When** guarda, **Then** el
   registro se acepta pero queda asignado al siguiente corte, y el sistema se lo indica.

---

### User Story 5 - Notificaciones internas (campana de alertas) (Priority: P3)

El sistema muestra una campana con notificaciones internas no leídas. El día límite de registro (14 y 29)
notifica automáticamente a los tutores activos que no hayan registrado clases en el periodo. El auxiliar
puede enviar manualmente una notificación a un tutor para comunicar novedades (por ejemplo, clases con
checks faltantes). El rechazo de una cuenta de cobro firmada también genera notificación.

**Why this priority**: mejora el cumplimiento de plazos pero el flujo de liquidación funciona sin ella.

**Independent Test**: un tutor sin clases en el periodo recibe la notificación el día 14; el auxiliar
envía una novedad a otro tutor y este la ve en la campana y la marca como leída.

**Acceptance Scenarios**:

1. **Given** el día 14 y un tutor activo sin clases registradas en el periodo, **When** inicia el día,
   **Then** el tutor tiene una notificación de recordatorio en su campana.
2. **Given** un auxiliar autenticado, **When** envía una novedad a un tutor con un mensaje, **Then** el
   tutor la ve en la campana con el contador de no leídas actualizado.
3. **Given** una notificación no leída, **When** el tutor la abre, **Then** se marca como leída.

---

### User Story 6 - Cuenta de cobro en PDF, firma, revisión y desembolso (Priority: P2)

Al aprobarse el corte de un tutor, el sistema genera automáticamente la cuenta de cobro en PDF con
consecutivo único, fecha de corte, nombre completo y cédula del tutor, desglose de sesiones aprobadas,
transporte, materiales y total a pagar. El tutor la descarga, la firma externamente y sube el archivo
firmado. El auxiliar o la Dueña revisa el archivo y lo aprueba o lo rechaza con motivo (notificando al
tutor, que debe subirlo de nuevo). Tras la transferencia bancaria externa, la Dueña la marca como
"Pagada" con la fecha de desembolso. El tutor consulta el estado en todo momento.

**Why this priority**: cierra el ciclo de pago al tutor; depende de la aprobación del corte (P2).

**Independent Test**: aprobar el corte de un tutor, descargar el PDF, subir un archivo firmado,
rechazarlo con motivo, volver a subirlo, aprobarlo y marcarlo como pagado, verificando los estados
visibles para el tutor en cada paso.

**Acceptance Scenarios**:

1. **Given** el corte de un tutor aprobado, **When** termina la aprobación, **Then** existe una cuenta de
   cobro con consecutivo único y estado "Generada" (GENERADA), cuyo total coincide con la suma de las
   clases aprobadas.
2. **Given** una cuenta "Generada", **When** el tutor sube el PDF firmado, **Then** el estado
   pasa a "Firmada subida" (FIRMADA_SUBIDA).
3. **Given** una cuenta en revisión, **When** el auxiliar la rechaza indicando el motivo, **Then** el
   estado pasa a "Rechazada", el tutor recibe una notificación con el motivo y puede subir un nuevo
   archivo.
4. **Given** una cuenta "Aprobada para pago" (APROBADA_PAGO), **When** la Dueña la marca como "Pagada" con la fecha de
   desembolso, **Then** el estado se actualiza y queda registrado quién la marcó y cuándo.
5. **Given** un Auxiliar Contable, **When** intenta marcar una cuenta como "Pagada", **Then** la acción
   es denegada.
6. **Given** un tutor, **When** intenta ver la cuenta de cobro de otro tutor, **Then** el acceso es
   denegado.
7. **Given** un archivo subido que no es PDF o supera el tamaño permitido, **When** el tutor intenta
   cargarlo, **Then** el sistema lo rechaza con un mensaje claro.

---

### User Story 7 - Dashboard financiero de la Dueña (Priority: P3)

La Dueña visualiza indicadores de ingresos por paquetes vendidos (y su estado de pago), egresos por
cuentas de cobro pagadas y pendientes, alertas activas de paquetes sin saldo y resumen de horas dictadas,
filtrables por periodo (quincena, mes o rango de fechas).

**Why this priority**: aporta visibilidad para la toma de decisiones, pero consume datos de los demás
módulos y no bloquea la operación.

**Independent Test**: con datos de prueba conocidos, verificar que cada indicador del dashboard coincide
con la suma manual de los registros del periodo seleccionado.

**Acceptance Scenarios**:

1. **Given** paquetes vendidos y cuentas de cobro en distintos estados, **When** la Dueña selecciona un
   mes, **Then** ve el total de ingresos por paquetes, egresos pagados y egresos pendientes del mes.
2. **Given** paquetes con saldo cero o negativo, **When** abre el dashboard, **Then** ve la lista de
   alertas activas con cliente, paquete y saldo.
3. **Given** un periodo seleccionado, **When** consulta el resumen de horas, **Then** ve las horas
   dictadas totales y por tutor.
4. **Given** un Auxiliar Contable o Tutor, **When** intenta abrir el dashboard financiero, **Then** el
   acceso es denegado.

---

### Edge Cases

- **Meses sin día 30 (febrero)**: el segundo corte del mes se realiza el último día del mes (28 o 29) y
  el plazo de registro es el día anterior.
- **Paquete grupal**: una clase grupal descuenta su duración una sola vez del saldo compartido, sin
  importar cuántos estudiantes asistan.
- **Clase con fecha futura**: se rechaza; solo se registran clases ya dictadas.
- **Clase con fecha de un corte ya cerrado**: se acepta y se asigna al corte abierto actual.
- **Duración inválida**: se rechazan duraciones de cero, negativas o mayores a 8 horas.
- **Tutor desactivado con clases pendientes**: sus clases y cuentas de cobro pendientes siguen su curso
  normal hasta el pago.
- **Paquete inactivo o de otro tutor**: el tutor no puede registrar clases sobre paquetes que no tiene
  asignados o que están cerrados.
- **Cambio de parámetros a mitad de quincena**: cada clase conserva los valores vigentes al registrarse;
  la cuenta de cobro no se recalcula.
- **Corte sin clases aprobadas**: no se genera cuenta de cobro para ese tutor en esa quincena.
- **Re-subida múltiple**: se conserva el historial de archivos firmados y motivos de rechazo.
- **Eliminación de una clase registrada**: se restituyen las horas al paquete y se reevalúa la alerta.
- **Estudiante que cumple la mayoría de edad**: se conserva el consentimiento original otorgado por el
  acudiente.

## Requirements *(mandatory)*

### Functional Requirements

**Usuarios, roles y acceso**

- **FR-001**: El sistema MUST permitir que solo la Dueña cree, edite, active y desactive cuentas de
  Tutores y Auxiliares Contables, y registros de Clientes y Estudiantes; MUST NOT existir
  auto-registro público. Clientes y Estudiantes MUST NOT tener acceso al sistema.
- **FR-002**: El sistema MUST registrar de cada tutor: nombre completo, cédula (única), correo (único),
  teléfono y estado activo/inactivo.
- **FR-003**: El sistema MUST registrar de cada cliente sus datos de contacto y de uno o varios
  estudiantes asociados, con fecha de nacimiento de cada estudiante.
- **FR-004**: El sistema MUST exigir para todo estudiante la fecha de autorización de tratamiento de
  datos, y para todo estudiante menor de edad los datos del acudiente/representante legal (nombre
  completo, documento, parentesco, teléfono y correo); MUST rechazar el registro si falta alguno.
- **FR-005**: El sistema MUST permitir adjuntar opcionalmente el soporte de la autorización de datos.
- **FR-006**: El sistema MUST aplicar roles jerárquicos en los que la Dueña posee todos los permisos del
  Auxiliar Contable más los propios.
- **FR-007**: El sistema MUST verificar permisos de rol y pertenencia del recurso en cada operación; un
  tutor solo accede a sus clases, sus cuentas de cobro y los paquetes/estudiantes que tiene asignados.
- **FR-008**: El sistema MUST impedir el inicio de sesión de usuarios inactivos y MUST conservar su
  historial; los usuarios no se eliminan físicamente si tienen movimientos asociados.

**Parámetros de negocio**

- **FR-009**: El sistema MUST permitir a la Dueña administrar los parámetros: tarifa base por hora del
  tutor para clases individuales, tarifa base por hora del tutor para clases grupales, auxilio de transporte presencial, tope de materiales por hora, tarifa de cobro por hora para
  paquetes individuales, tarifa de cobro por hora para paquetes grupales, precio fijo de hora extra
  individual (para cobrar horas de deuda), días de corte, plazo de
  registro de clases y fecha máxima de aprobación de cada quincena; ninguno MAY estar fijo en el
  sistema.
- **FR-010**: El sistema MUST conservar el historial completo de cambios de cada parámetro (valor
  anterior, valor nuevo, fecha de vigencia y usuario que lo cambió); los valores anteriores MUST NOT
  sobrescribirse ni eliminarse, y MUST poder consultarse qué valor estaba vigente en cualquier fecha.

**Paquetes y saldo**

- **FR-011**: El sistema MUST permitir a la Dueña crear paquetes de horas para un cliente, de tipo
  individual (un estudiante) o grupal (dos o más estudiantes), indicando horas compradas y tutores
  asignados.
- **FR-012**: El sistema MUST calcular el valor del paquete como horas × tarifa de cobro vigente según su
  tipo, y conservar ese valor aunque la tarifa cambie después.
- **FR-013**: El sistema MUST descontar automáticamente la duración de cada clase registrada del saldo de
  su paquete, y restituirla si la clase se elimina.
- **FR-014**: El sistema MUST permitir saldos en cero y negativos sin bloquear el registro de clases, y
  MUST activar una "Alerta de Deuda / Renovación" visible en el panel administrativo cuando el saldo sea
  menor o igual a cero.
- **FR-015**: El sistema MUST permitir a la Dueña saldar las horas negativas de un paquete eligiendo,
  caso por caso, una de dos opciones: (a) cobrarlas como clases extra individuales a precio fijo
  (parámetro), agregando un cargo extra al paquete anterior con su propio estado de pago; o
  (b) descontarlas de las horas del paquete nuevo del cliente. La decisión MUST quedar registrada con
  usuario y fecha, y la alerta MUST desactivarse una vez saldada la deuda.
- **FR-016**: El sistema MUST permitir a la Dueña marcar manualmente el estado de pago de un paquete
  ("Pendiente"/"Pagado") con fecha de pago; MUST NOT procesar pagos.

**Registro de clases y honorarios**

- **FR-017**: El sistema MUST permitir al tutor registrar una clase con fecha, paquete/estudiante
  asignado, duración (en fracciones de 15 minutos), modalidad (presencial/virtual) y gastos de
  materiales opcionales.
- **FR-018**: El sistema MUST calcular el valor de la clase como: tarifa base del tutor según el tipo
  de paquete (individual o grupal) × horas + auxilio de transporte (solo si es presencial) + materiales
  reportados.
- **FR-019**: El sistema MUST rechazar materiales que superen tope por hora × duración, indicando el
  máximo permitido; MUST NOT exigir soporte ni aprobación previa de los materiales.
- **FR-020**: El sistema MUST guardar con cada clase los valores de parámetros aplicados en su cálculo.
- **FR-021**: El sistema MUST permitir al tutor editar o eliminar sus clases mientras no tengan checks
  marcados y no haya vencido el plazo de registro del corte; después, solo el auxiliar o la Dueña pueden
  corregirlas antes de su aprobación, indicando un motivo obligatorio que queda registrado junto con el
  usuario, la fecha y los valores anteriores y nuevos; el tutor MUST ser notificado de la corrección.
- **FR-022**: El sistema MUST rechazar clases con fecha futura, duración no positiva o mayor a 8 horas,
  o sobre paquetes no asignados al tutor o inactivos.

**Cortes quincenales y auditoría**

- **FR-023**: El sistema MUST organizar la liquidación en cortes quincenales los días 15 y 30 de cada mes
  (último día del mes cuando no exista el 30), con plazo de registro hasta el día anterior y una fecha
  máxima de aprobación por quincena definida como parámetro configurable.
- **FR-024**: El sistema MUST asignar al siguiente corte abierto toda clase registrada después del plazo
  de registro del corte vigente, informando al tutor.
- **FR-025**: El sistema MUST permitir al Auxiliar Contable y a la Dueña marcar y desmarcar por clase los
  checks "Planeación verificada" y "Feedback verificado", registrando quién y cuándo.
- **FR-026**: El sistema MUST NOT permitir redactar, subir ni enviar planeaciones o feedback pedagógico.
- **FR-027**: El sistema MUST permitir al auxiliar o la Dueña aprobar el corte de cada tutor hasta la
  fecha máxima de aprobación de la quincena; al aprobarlo, las clases con ambos checks pasan a
  "Aprobada" y las demás a "Aplazada". Después de esa fecha MUST NOT permitirse aprobar clases para esa
  quincena.
- **FR-028**: El sistema MUST trasladar automáticamente al siguiente corte las clases aplazadas y todas
  las clases no aprobadas cuando vence la fecha máxima de aprobación de la quincena.
- **FR-029**: El sistema MUST bloquear la modificación de clases en estado "Aprobada" o "Liquidada".
- **FR-029a**: El sistema MUST pasar a "Liquidada" todas las clases de una cuenta de cobro cuando esta
  se marca como "Pagada".

**Notificaciones**

- **FR-030**: El sistema MUST ofrecer una campana de notificaciones internas con contador de no leídas
  para cada usuario.
- **FR-031**: El sistema MUST notificar automáticamente el día límite de registro a los tutores activos
  sin clases registradas en el periodo.
- **FR-032**: El sistema MUST permitir al auxiliar y a la Dueña enviar notificaciones manuales de
  novedades a uno o varios tutores.
- **FR-033**: El sistema MUST notificar al tutor cuando se genera su cuenta de cobro, cuando es
  rechazada (con el motivo) y cuando se marca como pagada.

**Cuentas de cobro**

- **FR-034**: El sistema MUST generar automáticamente, al aprobar el corte de un tutor con al menos una
  clase aprobada, una cuenta de cobro en PDF con consecutivo único e irrepetible, fecha de corte, nombre
  completo y cédula del tutor, desglose de cada clase aprobada (fecha, estudiante/paquete, duración,
  modalidad, valor), subtotales de honorarios, transporte y materiales, y total a pagar.
- **FR-035**: El sistema MUST permitir al tutor descargar su cuenta de cobro y subir el archivo firmado
  (solo PDF, máximo 5 MB).
- **FR-036**: El sistema MUST gestionar los estados de la cuenta de cobro: "Generada" (GENERADA) →
  "Firmada subida" (FIRMADA_SUBIDA) → "Rechazada" (RECHAZADA, vuelve a permitir carga) o "Aprobada para
  pago" (APROBADA_PAGO) → "Pagada" (PAGADA). Cualquier otra transición MUST rechazarse.
- **FR-037**: El sistema MUST exigir un motivo al rechazar un archivo firmado y conservar el historial de
  archivos y rechazos.
- **FR-038**: El sistema MUST permitir solo a la Dueña marcar una cuenta de cobro como "Pagada",
  registrando la fecha de desembolso, el usuario y el momento de la marcación.
- **FR-039**: El sistema MUST permitir al tutor consultar en todo momento el estado de cada una de sus
  cuentas de cobro.

**Dashboard**

- **FR-040**: El sistema MUST mostrar solo a la Dueña un dashboard con: ingresos por paquetes vendidos y cargos extra por deuda
  (totales y por estado de pago), egresos por cuentas de cobro pagadas y pendientes, alertas activas de
  paquetes sin saldo y horas dictadas (total y por tutor), filtrable por quincena, mes o rango de fechas.

**Transversales**

- **FR-041**: Todas las pantallas MUST ser usables en celular y escritorio, y todos los textos, estados
  y mensajes de error MUST estar en español.
- **FR-042**: El sistema MUST mostrar los montos en pesos colombianos (COP) y las fechas en formato
  DD/MM/AAAA.
- **FR-043**: El sistema MUST registrar en un historial de auditoría las acciones críticas: creación y
  cambio de usuarios, cambios de parámetros, marcación de checks, aprobación de cortes, rechazos y
  marcaciones de pago.

### Key Entities

- **Usuario**: persona con acceso al sistema; rol (Dueña, Auxiliar Contable, Tutor), datos de
  contacto, estado activo/inactivo.
- **Tutor (perfil)**: nombre completo, cédula, correo, teléfono; relacionado con sus clases y cuentas de
  cobro.
- **Cliente**: responsable de pago y contacto; agrupa uno o varios estudiantes y sus paquetes.
- **Estudiante**: nombre, fecha de nacimiento, fecha de autorización de datos, soporte opcional; si es
  menor, vinculado a un Acudiente.
- **Acudiente/Representante legal**: nombre, documento, parentesco, teléfono y correo de quien otorga el
  consentimiento.
- **Parámetro de configuración**: valor de negocio administrable (tarifas, transporte, tope de
  materiales, días de corte) con historial de vigencia.
- **Paquete de horas**: tipo (individual/grupal), cliente, estudiantes beneficiarios, tutores asignados,
  horas compradas, saldo, tarifa y valor aplicados, estado de pago, estado de alerta, cargos extra por
  horas de deuda y forma en que se saldó la deuda.
- **Cargo extra por deuda**: horas negativas cobradas como clases individuales a precio fijo; paquete
  asociado, horas, precio aplicado, valor, estado de pago.
- **Clase/Sesión**: tutor, paquete, fecha, duración, modalidad, materiales, valores aplicados, valor
  calculado, checks de verificación, estado (Pendiente de auditoría, Aprobada, Aplazada, Liquidada), corte asignado, cuenta de cobro asociada.
- **Corte quincenal**: fecha de corte, plazo de registro, fecha máxima de aprobación, estado (abierto/cerrado) y aprobaciones por
  tutor.
- **Cuenta de cobro**: consecutivo, tutor, corte, clases incluidas, subtotales, total, estado, archivos
  firmados, motivos de rechazo, fecha de desembolso.
- **Notificación**: destinatario, tipo, mensaje, fecha, leída/no leída.
- **Registro de auditoría**: usuario, acción, entidad afectada, fecha y hora.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un tutor registra una clase desde un celular en menos de 1 minuto y con no más de 5
  interacciones.
- **SC-002**: El 100% de los valores calculados de clases y cuentas de cobro coincide con el cálculo
  manual de las reglas de negocio en las pruebas de aceptación.
- **SC-003**: El auxiliar audita y aprueba el corte completo de los 26 tutores en menos de 2 horas.
- **SC-004**: El 100% de los estudiantes menores registrados tiene fecha de autorización y datos del
  acudiente.
- **SC-005**: Las alertas de deuda/renovación aparecen en el panel en el mismo momento en que se registra
  la clase que deja el saldo en cero o negativo.
- **SC-006**: Ninguna clase sin ambos checks aparece en una cuenta de cobro.
- **SC-007**: El sistema atiende simultáneamente a todos los usuarios internos de la empresa (≈ 30) sin que las
  pantallas tarden más de 2 segundos en responder.
- **SC-008**: El 90% de los tutores completa su primer registro de clase sin ayuda tras una demostración
  breve.
- **SC-009**: El tiempo de preparación de las cuentas de cobro de una quincena se reduce al menos un
  70% frente al proceso manual actual.

## Assumptions

- La autenticación se realiza con correo y contraseña; la Dueña entrega las credenciales iniciales y el
  usuario puede cambiar su contraseña.
- La tarifa base del tutor es única para todos los tutores dentro de cada tipo (individual/grupal); el
  auxilio de transporte se aplica igual a clases individuales y grupales.
- La mayoría de edad se determina por la fecha de nacimiento (18 años, legislación colombiana).
- La fecha de autorización de datos es obligatoria para todos los estudiantes; el acudiente solo es
  obligatorio para menores.
- Clientes y Estudiantes no acceden al sistema; la Dueña les comunica saldos y novedades por medios
  externos.
- La fecha máxima de aprobación de cada quincena es un parámetro; como valor inicial sugerido se
  usa el final del día de corte (15 o 30, hora de Colombia), modificable por la Dueña.
- La firma de la cuenta de cobro es externa (manuscrita escaneada o firma digital); el sistema no valida
  la firma, solo la recibe y permite revisarla.
- Las notificaciones son únicamente internas (campana); no se envían correos ni mensajes externos en
  esta versión.
- Se conservan los datos históricos de clases y cuentas de cobro indefinidamente para soporte contable.
- Fuera de alcance: pasarelas de pago, gestión de contenido pedagógico, facturación electrónica,
  agenda/programación de clases futuras y nómina.
