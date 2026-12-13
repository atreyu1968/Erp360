# ERP360 0.10.0-beta.1 — Consolidación de control de gestión

Esquema 94, sin migración. Desde Inicio o Contabilidad > Cuadro de mando de dirección > Diagnóstico de gestión. Lectura de Gestión, Contabilidad y Analítica. Revisa hasta 200 eventos por familia: revisiones presupuestarias, imputaciones analíticas, reglas, lotes, presupuestos por proyecto y objetivos KPI (solo los indicadores cuyas fuentes el usuario puede leer). Verifica huellas, contenido y ámbito, predecesores y separación de aprobaciones cuando corresponda. Una muestra parcial se identifica, no se declara auditada la totalidad. Cero registros es ausencia de datos para revisar, no prueba de preparación. El diagnóstico no modifica registros ni revela detalles de otras empresas.

Conciliación de un ejercicio y una dimensión exacta: comparación de ingresos, gastos y resultado del motor analítico con el diario de grupos 6/7 verificado, y con el motor presupuestario de la última revisión aprobada del presupuesto de mayor ID de ese ejercicio, si existe. Mismo corte contable y límites de los motores (5000 partidas analíticas). No sumar dimensiones distintas. Se muestran diferencias y número de partidas completamente imputadas; la imputación parcial no constituye corrupción. Si no existe presupuesto aprobado, se indica ausencia de comparación presupuestaria. Una conciliación correcta no demuestra que las imputaciones sean económicamente apropiadas. Estado comercial_ready siempre falso.

El CLI integrity_report.py mantiene auditoría de toda la base (solo para responsable autorizado con acceso local); no exponerlo por HTTP. Las pruebas nuevas verifican permisos, ámbito, muestreo, conciliación y detección de huella alterada en base desechable. Se conserva historial y pruebas de alfas previas. Prueba Chromium añadida. Pruebas pendientes de ejecución.

## Límites de beta
No certifica el ERP para producción comercial. Pendientes: pruebas de carga con empresas pobladas durante varios ejercicios, restauración de copias con datos completos de gestión, consolidación jerárquica, integración de costes indirectos en rentabilidad operativa, persistencia de escenarios y objetivos por centro, validación contable/fiscal independiente, seguridad y privacidad externas. No habilita envíos fiscales ni nóminas oficiales.

## Próxima fase
0.11 CRM: prospectos, oportunidades, embudo, actividad comercial, tareas y seguimiento; integración con contactos y ventas, sin duplicar la cartera.
