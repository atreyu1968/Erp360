# ERP360 0.8.0-beta.2 — Rectificaciones efectivas de jornada
Esquema 69. Laboratorio exclusivamente ficticio; no acredita cumplimiento laboral.

## Operativa
El trabajador solicita revisión de la hora de un fichaje existente. RRHH admite a revisión o deniega. Una solicitud admitida puede aplicarse mediante una segunda operación explícita desde Incidencias de fichaje. Se exige revisión vigente, pertenencia a empresa y permiso de escritura RRHH. La propuesta debe ser UTC, no futura y conservar el orden temporal efectivo. Se admite una sola rectificación aplicada por evento. La aplicación conserva el evento original, enlaza la solicitud y registra autor e instante de aplicación.

## Cómputo y consulta
La proyección hr_effective_attendance mantiene hora original y efectiva. El resumen individual, los indicadores de RRHH y Excel utilizan la hora efectiva. El historial original permanece intacto. El portal y RRHH disponen de una consulta de ambas horas. Las solicitudes admitidas sin aplicar no cambian los informes. La integridad verifica correspondencia de solicitud, evento, trabajador y empresa, y orden temporal efectivo.

## Límites
Solo rectificación de hora de eventos existentes; no inserción de fichajes omitidos, modificación de tipo, reversión, cierre de períodos ni firma. No hay doble autorización segregada ni cálculo legal de horas extras. La comparación con turnos sigue siendo orientativa y los informes se recalculan con la información vigente. Los datos no deben utilizarse en producción. Las sesiones abiertas y los fichajes incompletos requieren revisión.
