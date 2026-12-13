# ERP360 0.10.0 — Control de gestión, prototipo del motor
Rama independiente basada en la última versión integrada 0.9.0-alpha.15. No modifica la versión de aplicación, el esquema ni las rutas. No fusionar hasta estabilizar el laboratorio salarial.

## Núcleo inicial
Comparación exacta por empresa, ejercicio, período, cuenta de grupo 6/7 y centro. Sin centro significa no imputado, no todos los centros. Importes en céntimos enteros. Ingresos reales = haber menos debe; gastos reales = debe menos haber. Solo diario contabilizado, con corte de numeración y verificación de huellas; se excluyen asientos especiales de apertura, regularización y cierre, no las reversiones ordinarias. Se incorporan gastos e ingresos no presupuestados con indicador explícito. Desviación = real - previsto; favorable = desviación de ingresos o signo inverso de desviación de gastos. Margen = ingresos - gastos de los grupos incluidos; no equivale automáticamente a EBITDA, flujo de caja ni rentabilidad por producto.

## Pendiente antes de habilitar la función
1. Persistencia con revisiones de escenarios y aprobaciones, permisos propios y auditoría.
2. Interfaz de presupuesto mensual, importación controlada y duplicación de escenarios.
3. Informes de desviaciones y exportación XLSX/PDF con corte y alcance.
4. Centros de coste analíticos y reglas de reparto; no confundir con centros de trabajo.
5. Rentabilidad por producto, cliente, proyecto y cuadros de mando con conciliación contable.

Las pruebas iniciales cubren signos, partidas no presupuestadas, duplicados, importes, diario contabilizado, corte y ámbito empresarial. Ejecución pendiente. No se publica una versión instalable nueva desde esta rama.
