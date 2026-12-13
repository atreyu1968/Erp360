# ERP360 0.11.0-alpha.4 — Agenda comercial (núcleo API)

Esquema 97. Entrega de desarrollo: registro de actividades vinculadas a oportunidades; tareas internas, llamadas, correos, reuniones y visitas; fechas de vencimiento, filtros, paginación, estados pendiente/realizada/cancelada y revisión optimista. Historial inmutable y motivo obligatorio al cerrar. Permisos CRM y Clientes, aislamiento por empresa y restricción de contacto para prospectos marcados como no contactar. No envía correos, no realiza llamadas ni infiere consentimiento. No se crean documentos comerciales ni asientos.

API: GET/POST /api/c/{co}/crm/activities; GET/PUT /api/c/{co}/crm/activities/{id}. Los importes y etapas de la oportunidad no se modifican. Las actividades pendientes de una oportunidad cerrada no se cancelan automáticamente; pueden cerrarse o cancelarse manualmente. Las actividades de tipo tarea son internas. La restricción no contactar de prospectos no equivale a un registro general de consentimiento de clientes.

Interfaz CRM > Agenda comercial: vistas diaria, semanal (lunes a domingo), mensual y listado; fecha de referencia, estado, vencimientos, navegación temporal, filtro de oportunidad y paginación. Alta desde agenda o ficha de oportunidad; detalle, reprogramación, resultado, cancelación e historial. En móvil el calendario se convierte en una sucesión de días. Las vistas muestran la página de resultados, no totales completos por día. La fecha es de día completo, no cita horaria. El instalador admite el esquema 97. Prueba Chromium añadida.

Pendiente: validar CI de la última revisión, incluir actividades directas por cliente/prospecto, responsables, horas, zona horaria y recordatorios. No desplegar hasta verificar.
