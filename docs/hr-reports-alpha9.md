# ERP360 0.8.0-alpha.9 · Informes de RRHH
Esquema 67. Uso ficticio únicamente. Desde Recursos humanos → Informes de RRHH. Seleccionar intervalo inclusivo de hasta 93 días, zona horaria y centro actual opcional. Actualizar y descargar Excel.

## Criterios
- Plantilla total y activos administrativos: situación actual, incluyendo fichas inactivas en el total. No es plantilla histórica.
- Centro, puesto y departamento: asignación actual del trabajador; el filtro selecciona trabajadores, no atribuye cada evento a un centro histórico.
- Jornada prevista: minutos de turnos planificados no cancelados. Registrada: segundos de intervalos de trabajo cerrados, sin pausas y recortados al intervalo UTC derivado de la zona. Se advierte si la sesión no estaba finalizada al corte; la diferencia no equivale a horas extraordinarias ni a incumplimiento.
- Vacaciones, permisos y ausencias genéricas: días naturales aprobados que intersectan el período. Las solicitudes pendientes se cuentan como solicitudes, no días ni reservas. No se calcula una tasa legal de absentismo.
- Contratos registrados: acumulados, no necesariamente vigentes. Vencimientos: últimas fechas de fin registradas dentro del intervalo, incluidas finalizaciones planificadas. No se reconstruye el conocimiento disponible en una fecha pasada.
- XLSX: identificación del informe, resumen, plantilla y vencimientos; cantidades de tiempo en minutos o segundos, texto protegido frente a fórmulas. No incluye expediente confidencial. El archivo descargado debe custodiarse adecuadamente.

## Seguridad y alcance
Permiso de consulta RRHH y pertenencia a empresa para informe y exportación; no hay permiso separado de exportación todavía. Máximo 1000 trabajadores y 100000 eventos históricos anteriores al final del intervalo por consulta. Las consultas grandes se deben acotar por centro; el informe no es un sistema analítico masivo. La exportación recalcula con los filtros de la última consulta, por lo que puede reflejar cambios concurrentes posteriores.

## Pendientes
Indicadores históricos con fechas efectivas, calendarios oficiales y convenios, cálculo legal de ausencias, horas extraordinarias, cierre de jornada, rectificaciones, exportación oficial, informes PDF, métricas por centro histórico, auditoría de descarga y revisión de seguridad. No utilizar datos reales ni considerar el informe certificación de cumplimiento.
