# ERP360 0.8.0-alpha.4 · Ciclo de vida contractual
Esquema 62. Solo datos ficticios. El módulo registra hechos internos de ensayo, no actos jurídicos ni comunicaciones oficiales.

Desde RRHH → trabajador → Contratos internos → Ver contrato → Ciclo de vida contractual. Solo contratos registrados admiten modificaciones. Los datos originales son inmutables. Cada evento registra fecha de efectos, orden, motivo, usuario y condiciones resultantes. La fecha no puede retroceder ni superar el fin previsto vigente. Se permiten varios eventos el mismo día, en orden de registro. No se permiten eventos posteriores a una finalización registrada. No se permite rectificar ni anular eventos aún.

- Prórroga: amplía una fecha de fin existente, con efectos a más tardar en dicho fin.
- Jornada: minutos semanales; no valida límites legales ni convenio.
- Categoría: texto descriptivo, no clasificación oficial ni modificación automática de puesto organizativo.
- Finalización: establece el fin en la fecha de efectos. No calcula indemnizaciones ni modifica el estado administrativo del trabajador.
- Consulta a fecha: devuelve las condiciones registradas hasta ese día, incluso si el fin previsto ya se superó. No equivale a certificar vigencia laboral.
- Vencimientos: previsión paginada de las últimas fechas de fin registradas en el intervalo inclusivo, incluso finalizaciones programadas. No es una reconstrucción histórica de lo que se conocía entonces ni envía avisos automáticamente.

Control de pertenencia a empresa, permiso RRHH, revisión optimista por ordinal, historial protegido y auditoría. El informe de integridad reproduce las modificaciones para detectar inconsistencias. Pendientes: rectificación de eventos, validación normativa, convenios, documentación y firma, fechas laborales oficiales, cálculo de nóminas, alertas automáticas y revisión independiente. No utilizar en producción.
