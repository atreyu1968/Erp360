# ERP360 0.8.0-beta.6 — Cierres mensuales de jornada
Esquema 73. Laboratorio exclusivamente ficticio, no constituye cierre de nómina ni registro oficial.

## Operativa
RRHH → Cierres mensuales → Consultar mes. Seleccionar un mes completo finalizado y zona horaria. La primera operación fija la zona de cierre de la empresa para todas sus revisiones y meses posteriores. El sistema rechaza sesiones abiertas al corte (incluso las que se cierren después), y solicitudes de revisión pendientes o admitidas sin aplicar que afecten al período. El cierre captura plantilla y planificación actuales, datos de ausencias, vencimientos, horas efectivas y fichajes del mes. Máximo 1000 trabajadores, 100000 eventos históricos para el cálculo y 20000 eventos en el mes. La revisión de cierre conserva una instantánea JSON con huella SHA-256, autor, motivo y fecha. No es firma electrónica ni almacenamiento invulnerable.

Los fichajes con hora original dentro de un mes cerrado y las rectificaciones cuyo recorrido entre hora original y propuesta interseca el mes se bloquean en aplicación y SQLite. Se permite presentar una solicitud posterior, pero no aplicarla hasta reabrir. Se exige motivo y revisión vigente para cerrar o reabrir. La reapertura no elimina la instantánea anterior; el siguiente cierre crea una revisión nueva. No se bloquean modificaciones de planificación, contratos, ausencias o fichas organizativas: las copias anteriores conservan sus propios valores y los informes dinámicos pueden divergir. No se clasifican horas extraordinarias ni se generan nóminas.

## Exportación
En historial seleccionar una revisión cerrada, incluso si el mes fue reabierto. Excel completo con hojas de identificación, jornada y fichajes; PDF individual seleccionando trabajador de la instantánea. Los informes incluyen originales y horas efectivas UTC, origen y marca QR, revisión y huella de la instantánea. No se almacenan PDF o XLSX generados; se regeneran desde la copia de datos, no se garantiza identidad binaria de archivos regenerados. Exportación auditada. La copia contiene nombres y datos de jornada en claro en SQLite, igual que los registros operativos; no incluye expediente confidencial. Las exportaciones deben custodiarse.

## Pendientes
Cierre de nóminas, bloqueo integral de planificación y ausencias, política de conservación y borrado legal, sesiones que cruzan el límite mensual, fichajes omitidos y reversión de rectificaciones, exportación oficial, acuse de recepción, firma, auditoría independiente y pruebas de carga. No usar datos reales.
