# ERP360 0.8.0-alpha.6 · Calendarios y turnos
Esquema 64. Planificación interna de ensayo con datos ficticios; no es registro de jornada ni cálculo de cumplimiento laboral.

Desde Recursos humanos → trabajador → Turnos planificados → Nuevo tramo. Para una jornada partida, registrar dos tramos del mismo día. Cada tramo pertenece al centro actual del trabajador al registrarlo; los registros históricos conservan su centro. Los turnos nocturnos se dividen en dos fechas, usando la opción de fin a medianoche. Las horas son minutos de reloj local, no duración física ajustada por cambios de hora.

La pantalla general Planificación laboral permite filtrar fechas y centro, consultar el total de minutos planificados y cancelar tramos. El límite de consulta es de 93 días; los resultados se paginan y el total incluye todos los tramos vigentes del filtro, no solo la página. El calendario de centro permite registrar fechas especiales y cierres manuales. Un cierre impide planificar turnos; para cerrar una fecha con turnos deben cancelarse antes.

Las ausencias aprobadas y los tramos planificados son incompatibles en ambas direcciones; las solicitudes pendientes no bloquean. Las transacciones serializan las escrituras y evitan solapamientos simultáneos. Los tramos son inmutables salvo cancelación auditada. Los cierres tienen revisión optimista. El informe de integridad detecta centros incompatibles, solapamientos, cierres y ausencias conflictivas.

Pendientes: plantillas y rotaciones recurrentes, calendario gráfico, importación de festivos oficiales, planificación masiva, reglas de convenios y descansos, validación contra contratos y asignaciones futuras, gestión de cambios de centro o bajas administrativas con turnos futuros, zona horaria y horario de verano, fichajes reales, permisos específicos por centro y auditoría de seguridad. No se presupone que una fecha no configurada sea festivo ni que un turno registrado sea legal. No utilizar datos reales.
