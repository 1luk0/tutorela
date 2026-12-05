<!--
Sync Impact Report
- Version change: 1.0.0 → 1.1.0 (MINOR: se amplía la lista de dominios y se precisan reglas de
  fronteras; no se elimina ni redefine ningún principio)
- Principios modificados:
  - I. Monolito Modular con Fronteras Estrictas: se añade el dominio `settings` (parámetros de
    negocio con historial), se definen `core` y `shared` como capas transversales sin reglas de
    negocio, se permite la inversión de dependencias mediante interfaces ABC (puertos) y se exige
    verificación automática de fronteras.
  - III. Parametrización Dinámica: los parámetros se versionan (append-only) y pertenecen al
    dominio `settings`.
- Secciones añadidas: ninguna
- Secciones eliminadas: ninguna
- Origen: decisiones del plan técnico specs/001-tutorela-core-platform/plan.md (2026-12-05).
- Plantillas dependientes: leen la constitución en tiempo de ejecución; no se modificaron.
- TODOs diferidos: ninguno.
-->

# Tutorela Constitution

Tutorela es una plataforma web responsive de gestión académica, operativa y liquidación
quincenal de tutorías personalizadas. Esta constitución define las reglas no negociables que
rigen su diseño, construcción y evolución.

## Core Principles

### I. Monolito Modular con Fronteras Estrictas

- El sistema MUST construirse y desplegarse como una única aplicación (monolito).
- El código MUST organizarse por dominios de negocio independientes y desacoplados:
  `auth`, `users`, `settings`, `clients_packages`, `sessions`, `billing_cuts`,
  `notifications`, `dashboard`. Todo nuevo dominio requiere enmienda o justificación en el plan
  de la feature.
- `core` (configuración, base de datos, seguridad, excepciones, auditoría) y `shared`
  (interfaces de infraestructura y utilidades puras) son capas transversales: MUST NOT contener
  reglas de negocio de un dominio ni importar módulos de dominio.
- Ningún módulo MAY consultar ni modificar directamente las tablas, modelos o repositorios de
  otro módulo. Toda comunicación entre dominios MUST realizarse exclusivamente a través de la
  interfaz pública de las clases de Servicio del módulo dueño del dato.
- Las dependencias entre módulos MUST ser explícitas y acíclicas. Cuando un módulo necesite una
  capacidad de otro que crearía un ciclo, MUST declarar una interfaz `ABC` (puerto) propia que el
  otro módulo implemente (inversión de dependencias).
- Cada tabla MUST tener un único módulo dueño. Las claves foráneas entre tablas de distintos
  módulos están permitidas para integridad referencial, pero no habilitan el acceso directo.
- Las fronteras MUST verificarse con una prueba automática de arquitectura que falle si un
  módulo importa modelos o repositorios de otro.

**Rationale**: un monolito modular mantiene la simplicidad operativa de un solo despliegue y
permite escalar o extraer dominios en el futuro sin reescrituras, siempre que las fronteras
se respeten desde el primer día.

### II. Orientación a Objetos y SOLID

- Toda la lógica de negocio y el acceso a datos MUST modelarse mediante clases cohesivas
  (servicios, repositorios, entidades) aplicando encapsulamiento y, cuando aporte valor,
  herencia.
- Las dependencias de infraestructura externa (generación de PDF, almacenamiento de archivos,
  envío de notificaciones y similares) MUST abstraerse mediante clases base abstractas (`ABC`)
  e inyectarse en los servicios; los servicios MUST NOT depender de implementaciones concretas.
- El diseño MUST respetar los principios SOLID; en particular, cada clase tiene una única
  responsabilidad y la lógica de negocio MUST NOT residir en vistas, controladores ni
  plantillas.

**Rationale**: las abstracciones permiten sustituir proveedores y probar la lógica de forma
aislada, y la cohesión de clases mantiene el código comprensible y mantenible.

### III. Parametrización Dinámica (Cero Valores Hardcodeados)

- Ninguna tarifa, auxilio de transporte, tope de materiales, día de corte quincenal ni otro
  valor de negocio MAY estar hardcodeado en el código.
- Todo valor de negocio MUST gestionarse desde entidades de configuración persistidas y
  administrables por los roles autorizados desde la interfaz, pertenecientes al dominio
  `settings`.
- Los parámetros MUST versionarse sin sobrescribir ni borrar valores anteriores (historial con
  valor, fecha de vigencia y usuario), de modo que pueda consultarse el valor vigente en
  cualquier fecha.
- Los cálculos de liquidación MUST registrar los valores de configuración vigentes al momento
  del cálculo, de modo que los cambios posteriores no alteren cortes ya cerrados.

**Rationale**: las reglas comerciales cambian con frecuencia; la operación no debe depender
de un despliegue para ajustar una tarifa, y los cortes históricos deben ser reproducibles.

### IV. Usabilidad para Usuarios No Técnicos y Diseño Responsive

- Los flujos MUST diseñarse para tutores y personal administrativo no técnicos, con el mínimo
  número de clics necesario para completar cada tarea.
- Todo estado de negocio (p. ej., clase registrada, verificada, aprobada, pagada; paquete
  por agotarse) MUST mostrarse con etiquetas visuales inequívocas, y las situaciones de riesgo
  MUST generar alertas tempranas.
- Todos los textos de interfaz, mensajes de error y validaciones MUST estar en español claro,
  indicando qué ocurrió y cómo corregirlo.
- La interfaz MUST ser 100% responsive (móvil y escritorio). El registro de clases por parte
  del tutor MUST estar optimizado para completarse rápidamente desde un teléfono celular.

**Rationale**: la adopción del sistema depende de que usuarios sin formación técnica lo usen
sin fricción, principalmente desde el móvil.

### V. Control de Acceso Jerárquico Cerrado (RBAC)

- No existe auto-registro público. Únicamente la Dueña/Administradora MAY crear cuentas de
  Tutores, Auxiliares Contables y Clientes.
- Los roles MUST ser jerárquicos: la Dueña/Administradora hereda todos los permisos del
  Auxiliar Contable, además de los propios.
- Cada operación (lectura o escritura) MUST verificar en el servidor los permisos del rol y la
  pertenencia del recurso; ocultar elementos en la interfaz no constituye control de acceso.

**Rationale**: el sistema maneja datos personales y financieros sensibles; un modelo cerrado
y verificado en cada operación minimiza el riesgo de accesos indebidos.

### VI. Cero Procesamiento Financiero Interno

- Tutorela MUST NOT integrar pasarelas de pago ni ejecutar transacciones financieras.
- Todos los ingresos de clientes y desembolsos a tutores se realizan por medios bancarios
  externos; el sistema MUST limitarse a calcular, registrar y conciliar mediante marcación
  manual de estado (p. ej., "pendiente", "pagado"), dejando trazabilidad de quién y cuándo
  marcó cada cambio.

**Rationale**: excluir el procesamiento de pagos reduce la superficie regulatoria y de
seguridad, y se ajusta a la operación real del negocio.

### VII. Gestión Pedagógica Externa

- El sistema MUST NOT permitir redactar, subir, almacenar ni enviar planeaciones o feedback
  pedagógico.
- El sistema MUST registrar únicamente la verificación manual (check de cumplimiento externo)
  de planeación y feedback, y dicha verificación MUST ser condición bloqueante para aprobar
  los honorarios de la clase correspondiente.

**Rationale**: el contenido pedagógico se gestiona en herramientas externas; Tutorela solo
controla su cumplimiento como requisito de pago.

### VIII. Cumplimiento Normativo de Protección de Datos y Menores (Colombia)

- El tratamiento de datos personales MUST cumplir la Ley 1581 de 2012 (Habeas Data) y la
  Ley 1098 de 2006 (Código de la Infancia y la Adolescencia).
- Todo registro de cliente/estudiante menor de edad MUST almacenar obligatoriamente la fecha
  de autorización de tratamiento de datos y los datos del acudiente/representante legal que
  otorga el consentimiento. El sistema MUST rechazar el registro si falta cualquiera de ellos.
- Los datos personales MUST usarse solo para la finalidad autorizada y exponerse únicamente a
  los roles que los requieran.

**Rationale**: el incumplimiento normativo expone al negocio a sanciones y vulnera derechos
de menores; la validación obligatoria lo hace imposible por omisión.

### IX. Seguridad y Calidad Verificable

- Toda entrada de usuario MUST validarse estrictamente en el servidor (tipo, formato, rango y
  reglas de negocio), independientemente de la validación en el cliente.
- El sistema MUST protegerse contra las vulnerabilidades del OWASP Top 10 (inyección, control
  de acceso roto, XSS, CSRF, exposición de datos sensibles, configuración insegura, entre
  otras). Las credenciales MUST almacenarse con hashing seguro y los secretos MUST NOT
  versionarse en el repositorio.
- Las clases de servicio críticas (liquidación de cortes, consumo de paquetes, aprobación de
  honorarios, control de permisos y validaciones normativas) MUST contar con pruebas
  unitarias automatizadas que se ejecuten antes de integrar cambios.

**Rationale**: los errores en cálculos financieros o en permisos tienen impacto directo en
personas reales; las pruebas y la validación estricta los detectan antes de producción.

## Alcance y Restricciones del Dominio

- **Dentro del alcance**: gestión de usuarios y roles, clientes/estudiantes y paquetes de
  tutorías, registro y verificación de sesiones, cortes y liquidación quincenal,
  notificaciones internas y tableros de seguimiento.
- **Fuera del alcance (por constitución)**: pasarelas de pago o transferencias (Principio VI),
  gestión de contenido pedagógico (Principio VII) y registro público de usuarios
  (Principio V). Cualquier propuesta que los incluya MUST tramitarse como enmienda.
- El idioma de la interfaz y de los mensajes al usuario MUST ser español.
- Las monedas, fechas y formatos MUST seguir la convención colombiana (COP, DD/MM/AAAA).

## Flujo de Desarrollo y Puertas de Calidad

- Cada feature MUST pasar por especificación, plan y tareas (Spec Kit) antes de su
  implementación; el plan MUST incluir una verificación explícita de cumplimiento con esta
  constitución ("Constitution Check").
- Toda revisión de código MUST verificar: respeto de fronteras entre módulos (I), uso de
  servicios y abstracciones (II), ausencia de valores de negocio hardcodeados (III),
  textos en español y comportamiento responsive (IV), verificación de permisos en servidor
  (V) y validación de entradas (IX).
- Ningún cambio que afecte clases de servicio críticas MAY integrarse si sus pruebas
  unitarias fallan o no existen.
- Cualquier desviación de un principio MUST documentarse y justificarse en la sección de
  complejidad del plan, con la alternativa más simple que fue descartada y por qué.

## Governance

- Esta constitución prevalece sobre cualquier otra práctica, guía o preferencia del proyecto.
  En caso de conflicto, rige la constitución.
- **Enmiendas**: toda modificación MUST proponerse por escrito, indicar los principios
  afectados, el impacto en especificaciones/planes existentes y, si aplica, un plan de
  migración; se registra actualizando este documento y su versión.
- **Versionado** (SemVer):
  - MAJOR: eliminación o redefinición incompatible de un principio o regla de gobierno.
  - MINOR: nuevo principio o sección, o ampliación material de la guía existente.
  - PATCH: aclaraciones, redacción o correcciones no semánticas.
- **Revisión de cumplimiento**: cada plan de feature y cada revisión de código MUST verificar
  el cumplimiento de esta constitución; los incumplimientos detectados bloquean la
  integración hasta corregirse o justificarse formalmente.

**Version**: 1.1.0 | **Ratified**: 2026-12-05 | **Last Amended**: 2026-12-05
