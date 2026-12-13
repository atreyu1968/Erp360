# ERP360 0.8.0-alpha.7 · Registro de jornada
Esquema 65. Laboratorio exclusivamente con datos ficticios. No acredita cumplimiento de obligaciones laborales ni sustituye un registro oficial.

## Operativa
Recursos humanos → Ver trabajador → Registro de jornada. El responsable registra entrada, inicio de pausa, fin de pausa y salida con confirmación. Solo se ofrecen las transiciones posibles. Se admite cerrar una sesión desde pausa; no se contabiliza el tiempo pausado. Un trabajador inactivo no puede iniciar jornada nueva, pero se permite finalizar una sesión ya abierta.

Cada evento conserva empresa, trabajador, centro de entrada, instante UTC generado por el servidor, responsable, origen supervisor, ordinal y clave idempotente. No se admiten fechas proporcionadas por cliente. Los reintentos de la misma petición y responsable no crean duplicados; la revisión evita acciones sobre estados desactualizados. Los registros no se modifican ni se borran desde la aplicación. La protección SQLite no impide manipulación por un operador con control del servidor.

## Resumen
Se selecciona intervalo inclusivo de hasta 93 días y zona Canarias, Península o UTC. Se calculan segundos de trabajo de intervalos cerrados, excluidas pausas y recortados al intervalo. Se incluye el siguiente evento si cierra un tramo que cruza el final consultado. Si la sesión estaba abierta al corte se muestra advertencia; no se interpreta la diferencia como saldo definitivo. Se compara con minutos de reloj local de los turnos planificados, sin calcular extras, compensaciones ni nóminas. Las duraciones reales UTC pueden diferir de la planificación en cambios de hora.

## Pendientes
Identidad y autoservicio del trabajador, kiosco, QR, incidencias y rectificaciones con historial, exportación diaria/mensual, cierre y conservación de períodos, revisión de permisos, sincronización y vigilancia de reloj, zona por centro, validación contractual, integración de nómina y auditoría independiente. No se bloquea el registro de trabajo real por falta de turno o existencia de ausencia: deberán tratarse como incidencias. No usar con datos reales.
