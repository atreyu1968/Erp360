# ERP360 0.8.0-alpha.5 · Vacaciones y ausencias
Esquema 63. Laboratorio de planificación interna, exclusivamente con datos ficticios. No acredita derechos laborales ni comunica bajas.

## Uso
Desde Recursos humanos → Ver trabajador → Vacaciones y ausencias. Seleccionar el ejercicio y abrir Saldo anual para asignar el cupo. Crear solicitudes con tipo (vacaciones, permiso genérico, ausencia genérica), inicio y fin. La lista general permite consultar y resolver solicitudes por ejercicio y estado. El saldo muestra cupo, días aprobados, pendientes y disponibles.

## Reglas
- Días naturales inclusivos, ejercicio único por solicitud. Dividir intervalos que crucen el 31 de diciembre.
- Cupo manual de 0 a 366 días por trabajador y año. No hay devengo, prorrateo, arrastre ni cálculo de convenio.
- Solicitudes pendientes no reservan saldo; las aprobadas de cualquier tipo no se solapan para un mismo trabajador.
- Solo vacaciones aprobadas consumen cupo. Cancelar una aprobación recupera saldo; no se puede reducir el cupo por debajo del consumo.
- Pendiente → aprobada, denegada o cancelada; aprobada → cancelada. Historial inmutable, revisión optimista y transacciones de escritura.
- No se almacenan motivos médicos ni texto libre en solicitudes. Los permisos existentes RRHH permiten consultar o gestionar; no hay autoservicio, segregación de aprobación, restricción adicional por centro ni permiso específico de ausencias todavía.
- Los permisos y ausencias genéricos no determinan retribución, justificación, diagnóstico ni contingencia.
- El informe de integridad detecta solapamientos, saldo insuficiente e inconsistencias del historial.

## Pendiente antes de producción
Calendario gráfico y calendario laboral oficial por centro, jornadas y festivos, cupos por convenio y devengo, validación de relación laboral y períodos contractuales, permisos retribuidos, flujos de aprobación segregados, portal del trabajador, documentación y protección reforzada, cierre de períodos y enlace con nómina. No introducir datos reales.
