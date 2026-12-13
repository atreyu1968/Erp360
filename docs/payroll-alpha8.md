# ERP360 0.9.0-alpha.8 — Incidencias salariales
Esquema 81. Exclusivamente datos sintéticos. No calcula prestaciones legales ni genera nóminas oficiales.

## Operativa
En un borrador activo con cierre vigente, abrir Incidencias salariales. Introducir una incidencia ficticia, intervalo completo de hasta 730 días, base diaria manual y entre 1 y 20 tramos consecutivos que cubran todos los días del intervalo. Los tramos se numeran desde el primer día del intervalo, aunque comience en un mes anterior. Para cada tramo se introducen porcentajes de prestación y complemento, con dos decimales porcentuales. Su suma no puede superar el 100 % como límite técnico de esta simulación, no como regla legal. No hay porcentajes legales preconfigurados.

El motor intersecta cada tramo con el mes del borrador y calcula por separado base diaria × días del mes × porcentaje, redondeando al céntimo por tramo. No valida días cotizados, carencias, contingencias, bases reguladoras, recaídas ni calendarios de pago. No asigna responsabilidades legales al pagador. Se admiten hasta 20 intervalos no solapados por revisión, sin reconciliación entre borradores. La modalidad IT u otra es exclusivamente sintética. No se admiten campos libres, diagnósticos ni documentos médicos.

Cada revisión conserva parámetros, días, resultados, origen y huella SHA-256, responsable y fecha. No se modifica el histórico. Reapertura del cierre o cancelación bloquean nuevas revisiones. Las estimaciones no modifican los conceptos, cuotas, retenciones ni cálculo integrado; no generan pagos, asientos o comunicaciones oficiales.

## Validación
Pruebas API de recorte mensual, tramos, rangos, rechazo de campos ajenos, solapamiento, redondeo, aislamiento, concurrencia, histórico y no modificación del cálculo integrado. Prueba Chromium de configuración y consulta de tramos. Informe de integridad recalcula las estimaciones. Pendiente ejecución CI; no fusionar antes de validar Alfa 7.

## Pendientes
Verificación de reglas oficiales, contingencias y modalidades de pago, convenios y complementos, cotización e IRPF durante incidencias, conciliación con ausencias y períodos anteriores, protección específica de información laboral sensible y políticas de conservación, integración controlada en nómina, pruebas independientes. Aunque no se almacenen diagnósticos, la propia categoría IT y sus fechas serían datos sensibles si se refirieran a una persona real: el almacenamiento actual no está habilitado para ese uso. No introducir datos reales.
