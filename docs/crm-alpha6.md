# CRM Alfa 6 — Marketing y campañas

Versión 0.11.0-alpha.6, esquema 103. Rama experimental dependiente de Alfa 5.

## Registro inicial
- Campañas por empresa, código único, nombre, objetivo, canal, fechas, presupuesto previsto en céntimos, centro y responsable.
- Estados: borrador, planificada, activa, pausada, finalizada, cancelada. Transiciones controladas; estados finales inmutables.
- Revisión optimista, historial protegido y auditoría. Los cierres no modifican la planificación.
- Acceso de lectura según permisos generales y política CRM; en modo asignado la gestión global queda reservada a administradores. Solo administradores modifican campañas.
- Filtros, recuentos por estado, presupuesto de selección, paginación y ficha de detalle.
- API: GET/POST /api/c/{co}/crm/campaigns; GET /options; GET/PUT /{i}.
- Interfaz: CRM → Prospectos → Campañas.

## Límites
El registro es de planificación manual. Activar una campaña no envía mensajes, no acredita consentimiento y no contabiliza gastos. No se restringen fechas de activación por reloj; las fechas son planificadas. Pendientes segmentación, autorización de comunicaciones, destinatarios, ejecución manual, costes reales, conversiones y retorno económico. Pruebas API incorporadas, pendientes de CI. No publicar antes de validar Alfa 5.
