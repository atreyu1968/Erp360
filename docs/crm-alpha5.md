# ERP360 0.11.0-alpha.5 — Equipos y responsabilidad comercial

Esquema 98. Equipos por empresa y centro opcional, código único, responsable, miembros, estados activo/inactivo, revisiones y motivo obligatorio. Los administradores pueden crear y editar equipos, asignar y desasignar oportunidades abiertas. Usuarios con lectura CRM y Clientes consultan fichas e historial. Los miembros activos elegibles necesitan pertenencia vigente a la empresa y permisos CRM de escritura y Clientes de lectura/escritura. Una asignación deja de ser efectiva cuando pierde elegibilidad el propietario o responsable, se desactiva el equipo o deja de estar activo el centro. No se eliminan historiales. No se cambian permisos por asignar una oportunidad.

Interfaz: Equipos comerciales desde prospectos, embudo y agenda; creación y edición del equipo, historial y asignación desde ficha de oportunidad. Pruebas API y navegador incorporadas, pendientes de resultados de CI. Instalador ajustado a esquema 98.

Límites: asignaciones organizativas, no ACL por equipo o centro; no hay asignación directa de cartera de clientes, agenda por responsable, objetivos o informes individuales en esta entrega. Solo administradores modifican equipos y asignaciones. Los ID históricos pueden corresponder a usuarios retirados de la empresa. No desplegar hasta comprobar pruebas y consolidar Alfa 4.
