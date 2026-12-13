# ERP360 0.9.0-beta.1 — Estabilización del laboratorio de nóminas
Esquema 89. No constituye una beta comercial ni habilita datos reales, pagos, contabilización o presentaciones oficiales.

## Revisión de código y correcciones
- Etiquetas de campos y selectores: escapar texto antes de insertarlo en HTML. La etiqueta de un concepto salarial puede proceder del catálogo y no debe interpretarse como marcado.
- Cierre de diálogo: retirar todos los campos, cabeceras y mensajes del DOM. Reduce exposición residual al cambiar de empresa o cerrar sesión; no garantiza borrado de memoria ni sustituye controles de acceso.
- Remesas: el selector solo ofrece cuentas generales; la lectura verifica importes, huellas y trabajador de origen. La exportación de remesas autorizadas exige revalidar cuenta, fecha y datos salariales. Si se modifican, cancelar y preparar una nueva remesa. La consulta histórica permanece disponible.
- Índices para búsquedas de nóminas por empresa y mes, reservas y expedientes. No se afirma una mejora medida de rendimiento.
- Diagnóstico salarial: Nóminas > Consultar mes > Diagnóstico salarial. Requiere lectura de Nóminas, Contabilidad, Tesorería e Intercambio. Recuentos por empresa y verificación de hasta 1000 cierres, remesas y expedientes recientes por grupo; aviso de truncamiento y búsqueda de reservas duplicadas. No sustituye integrity_report.py, que comprueba la base completa.

## Pruebas añadidas (pendientes de ejecución)
Escenario sintético de contratación, cálculo, propuesta, cierre, informes, remesa y expediente; exportación rechazada tras modificar banco; segregación y aislamiento; copia SQLite de base poblada, inspección integral, reapertura de copia en entorno de prueba y migración repetida; comparación de totales y huellas. Chromium: diagnóstico, escape de etiqueta y limpieza de diálogo. Las regresiones de Alfa 14 y Alfa 15 pasaron las cinco tareas de CI antes y después de integrarse.

## Bloqueos comerciales
Cálculo legal y convenios; cotización e IRPF reales; rectificación controlada de nóminas cerradas; identificación fiscal y bancaria protegida; formatos y canales oficiales por ejercicio; conciliación de pagos, políticas de conservación y derechos; auditoría independiente de seguridad; carga y pruebas con usuarios reales en infraestructura objetivo; manuales y procedimientos. Las agrupaciones organizativas históricas por nombre necesitan identificadores estables. Las huellas SHA-256 sin firma no protegen contra un administrador de base de datos con acceso irrestricto. No se ha realizado una auditoría jurídica, de penetración, de rendimiento o de recuperación en servidor de producción.

## Criterio de aceptación
Cinco tareas CI satisfactorias, sin regresiones, copia recuperable y coherente, sin incidencias del escenario sintético. Revisión externa y pruebas de aceptación adicionales antes de cualquier comercialización. La etiqueta beta se refiere únicamente a la madurez del laboratorio.
