# ERP360 0.11.0-alpha.4 — Agenda comercial (núcleo API)

Esquema 97. Primera entrega: registro de actividades vinculadas a oportunidades; tareas internas, llamadas, correos, reuniones y visitas; fechas de vencimiento, filtros, paginación, estados pendiente/realizada/cancelada y revisión optimista. Historial inmutable y motivo obligatorio al cerrar. Permisos CRM y Clientes, aislamiento por empresa y restricción de contacto para prospectos marcados como no contactar. No envía correos, no realiza llamadas ni infiere consentimiento. No se crean documentos comerciales ni asientos.

API: GET/POST /api/c/{co}/crm/activities; GET/PUT /api/c/{co}/crm/activities/{id}. Los importes y etapas de la oportunidad no se modifican. Las actividades pendientes de una oportunidad cerrada no se cancelan automáticamente; pueden cerrarse o cancelarse manualmente. Las actividades de tipo tarea son internas. La restricción no contactar de prospectos no equivale a un registro general de consentimiento de clientes.

Pendiente: interfaz de agenda, calendario y filtros visuales, actividades directas por cliente/prospecto, responsables, zona horaria, recordatorios, revisión de migración y ejecución CI. Rama experimental dependiente de Alfa 3; no desplegar hasta completar y verificar.
