# ERP360 0.9.0-alpha.15 — Informes salariales internos
Esquema 87, sin tablas nuevas. Exclusivamente datos sintéticos.

En Nóminas > Consultar mes > Informes salariales, elegir hasta doce meses consecutivos. Solo se incluyen nóminas cerradas. Se reconcilian las huellas y revisiones del cálculo, propuesta contable, aprobación y cierre de jornada, reutilizando la validación histórica del recibo. Se excluyen borradores abiertos o cancelados. El coste empresarial es parcial: devengado más cotizaciones empresariales simuladas, no coste laboral integral.

Resumen total y mensual; acumulados por trabajador (ID y código), centro y departamento históricos al cierre de jornada (agrupados por nombre, no por ID; nombres coincidentes se agrupan y cambios de nombre pueden separar grupos), retenciones por ejercicio simulado de la fecha prevista de pago dentro del intervalo de devengo seleccionado. No es un certificado de retenciones ni un informe fiscal por fecha efectiva de pago. No se incluyen finiquitos separados ni datos de cuentas bancarias, NIF o NUSS.

Exportación Excel con importes en EUR y PDF interno, ambos con huella de los datos, trazabilidad y auditoría de descarga. Requiere lectura de Nóminas. Máximo 5000 nóminas; PDF limitado a 2500 filas sumadas. Acotar el período si se supera el límite. La descarga recalcula el informe; no constituye un archivo firmado ni una declaración oficial.

Pruebas API, Excel, PDF, exclusión de borradores y recorrido Chromium añadidas. Pendiente ejecución CI. No usar con datos reales.
