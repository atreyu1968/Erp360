# ERP360 0.11.0-alpha.5 — Equipos y responsabilidad comercial

Esquema 100. Equipos por empresa y centro opcional, código único, responsable, miembros, estados activo/inactivo, revisiones y motivo obligatorio. Los administradores pueden crear y editar equipos, asignar y desasignar oportunidades abiertas. Usuarios con lectura CRM y Clientes consultan fichas e historial. Los miembros activos elegibles necesitan pertenencia vigente a la empresa y permisos CRM de escritura y Clientes de lectura/escritura. Una asignación deja de ser efectiva cuando pierde elegibilidad el propietario o responsable, se desactiva el equipo o deja de estar activo el centro. No se eliminan historiales. No se cambian permisos por asignar una oportunidad.

Interfaz: Equipos comerciales desde prospectos, embudo y agenda; creación y edición del equipo, historial y asignación desde ficha de oportunidad. Pruebas API y navegador incorporadas, pendientes de resultados de CI. Instalador ajustado a esquema 100.

Límites: asignaciones organizativas, no ACL por equipo o centro; no hay asignación directa de cartera de clientes, agenda por responsable, objetivos o informes individuales en esta entrega. Solo administradores modifican equipos y asignaciones. Los ID históricos pueden corresponder a usuarios retirados de la empresa. No desplegar hasta comprobar pruebas y consolidar Alfa 4.

## Cartera y actividad comercial

Vista de oportunidades abiertas con filtros por equipo, comercial y vigencia de asignación (vigente, requiere revisión/sin asignar, todas). Totales de toda la selección: oportunidades, orígenes distintos, importe estimado, ponderado, actividades pendientes y vencidas. Actividades vinculadas a las oportunidades de la cartera actual; se muestran las primeras 100 por fecha. Las oportunidades se paginan de 100 en 100. No representa cartera contractual de clientes, ventas reales, autoría histórica ni asignación independiente de citas. La vista no modifica ACL. Pruebas API añadidas. Pendientes objetivos cuantificados, asignaciones directas de clientes y control de acceso granular.

## Objetivos mensuales

Objetivos de equipo e individuales por mes, en número de oportunidades ganadas e importe comercial estimado sin impuestos. Alta y revisión por administrador, motivo obligatorio, control optimista e historial protegido. Se comparan con oportunidades ganadas según fecha de cierre y última asignación registrada, no necesariamente elegible en el momento del cierre; no son ventas facturadas ni ingresos contables. Los objetivos de equipo e individuales se solapan: no se agregan. No incluye cartera directa, objetivos de facturación, comisiones o ACL granular. Prueba API incorporada; pendiente CI de la revisión actual.

## Cartera directa de clientes

Asignación independiente de clientes existentes a equipo y comercial. Historial inmutable, motivo obligatorio, revisión optimista, filtros y paginación. Solo administradores modifican asignaciones; consulta con CRM y Clientes. Los clientes inactivos o los responsables/equipos sin elegibilidad vigente aparecen para revisión. La desasignación conserva el historial. No modifica oportunidades existentes, no concede permisos ni acredita autorización de comunicaciones. Pruebas API añadidas. Pendientes CI final, agenda individual completa y ACL granular.

## Mi escritorio comercial

Pantalla principal de trabajo personal, con clientes activos de asignación directa, oportunidades abiertas, importes estimados, actividades pendientes de oportunidades asignadas (incluidas las cerradas), filtro de vencidas y objetivos individuales por mes. Las cuatro secciones se paginan de forma independiente. La identidad se resuelve en servidor desde la sesión; no acepta un propietario elegido por el cliente. Se incluyen únicamente asignaciones con equipo, centro y miembros vigentes. No altera el esquema 100. Las pruebas API y navegador se incorporan a la regresión. Las actividades heredan el responsable de la oportunidad: todavía no tienen propietario independiente ni citas horarias. La pantalla no cambia los permisos generales ni implanta ACL por fila; los demás puntos de entrada mantienen las autorizaciones anteriores.
