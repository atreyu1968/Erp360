# CRM Alfa 6 — Marketing y campañas

Versión 0.11.0-alpha.6, esquema 107. Rama experimental sobre Alfa 5 integrada en main.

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

## Segmentación comercial (esquema 104)

Motor de segmentos reutilizables por empresa con código único, revisión optimista, estado activo/inactivo, historial protegido y filtros combinados mediante Y. Los clientes activos se filtran por nombre/correo, municipio, provincia, país y disponibilidad de correo/teléfono; los prospectos abiertos por nombre/correo, origen, estado y disponibilidad de datos. Los filtros geográficos solo se aplican al tipo cliente y los de origen/estado al tipo prospecto; se rechazan combinaciones ambiguas. Excluye clientes inactivos y prospectos convertidos o descartados; por defecto excluye prospectos marcados no contactar. La previsualización paginada puede mostrar bloqueados para revisión, nunca para envío. No presume autorización por datos de contacto ni por relación comercial; clientes y prospectos son candidatos no verificados. No se deduplican identidades entre ambos registros. Los segmentos son dinámicos; no constituyen una instantánea de destinatarios de campaña. Lectura bajo política global CRM; modificación por administrador. API /crm/segments y /preview; interfaz desde Campañas → Segmentos comerciales. Pruebas API añadidas, pendiente CI. Próximos bloques: registro de autorizaciones, listas de destinatarios con exclusiones y registro manual de acciones.

## Evidencias de comunicaciones (esquema 105)

Registro independiente por identidad y canal (correo y teléfono), con estados no verificado, documentado y bloqueado, referencia de evidencia y motivo. Revisión optimista, historial protegido y auditoría. Los datos se vinculan al destino registrado: si cambia, la evidencia anterior no se considera vigente. Los bloqueos de prospectos y los de prospectos convertidos asociados al cliente prevalecen; un bloqueo vigente del mismo destino exacto en la empresa también prevalece sobre otras identidades. El desbloqueo requiere referencia documental. La comparación telefónica es literal tras recortar espacios; no normaliza números internacionales. La supresión por destino se basa en los últimos registros, no en una lista histórica independiente. No se verifica jurídicamente la evidencia ni se otorga permiso de envío. La previsualización muestra estados por canal y permite revisar el historial, con modificación reservada a administradores. Pruebas API incorporadas, pendientes de CI. No hay envío, ni listas definitivas, ni gestión automática de plazos de conservación, derechos de protección de datos o deduplicación completa. No utilizar como sistema autónomo de cumplimiento normativo.

## Destinatarios de campaña (esquema 106)

Preparación manual desde segmentos activos para campañas en borrador o planificadas, canales correo/teléfono compatibles. Se comprueba revisión de segmento y campaña, evidencia vigente, bloqueo, destino y duplicados por identidad y destino exacto normalizado. Máximo 5000 candidatos por operación y registros por campaña. La previsualización no reserva ni envía; se recalcula al confirmar. Instantánea inmutable con referencia a revisión del segmento y de evidencia; exclusión motivada e irreversible dentro de la campaña, sin borrar historial. La consulta revalida el destino, estado, bloqueos y canal actual. La evidencia documentada no es autorización jurídica. No hay envío ni exportación de listas, normalización internacional de teléfonos, borrado por conservación ni reimportación de exclusiones. Se corrigió el orden de registro de migraciones de marketing en app.py: estaban antes de las del CRM y causaban esquema final 102 y referencias a tablas aún no creadas. Nueva regresión pendiente.

## Acciones y respuestas de campaña (esquema 107)

Registro manual e inmutable de acciones salientes ya realizadas y respuestas entrantes, con fecha, resultado, nota, actor, revisión de campaña y clave de idempotencia. Las salientes requieren campaña activa, fecha dentro del periodo, destinatario no excluido, evidencia actual documentada, destino coincidente y declaración expresa de revisión. No demuestra que la acción histórica fuera legal; los bloqueos actuales impiden registrar salientes por esta vía y requieren revisión administrativa separada. Las respuestas pueden registrarse incluso tras finalizar o cancelar una campaña iniciada. La oposición registra exclusión y bloqueo conservador por identidad/canal (sin borrar registros); si ya existía otro bloqueo se conserva. La fecha no puede ser futura. Indicadores por fila/canal, no personas únicas. No realiza llamadas, envíos ni comunicaciones externas. Pendientes costes, conversiones, rectificaciones del registro, protección de datos y auditoría integral. Pruebas API añadidas. En la revisión 53ca3000ba39 se superaron instalación Windows/Linux, navegador y dependencias; regresión general pendiente al consultar.
