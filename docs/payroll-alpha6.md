# ERP360 0.9.0-alpha.6 — Cálculo integrado de nómina
Esquema 79. Solo datos ficticios. No es una nómina legal ni autoriza pagos.

En un borrador activo con cierre vigente, guardar los devengos y deducciones manuales, simulación de cotizaciones y simulación de IRPF. Abrir Cálculo integrado. El servidor comprueba las revisiones vigentes, huellas, versiones activas de conceptos y reglas de cotización, y recalcula cuotas y retención. Si falta un origen, queda desactualizado o no hay devengos, impide guardar. El responsable debe confirmar que las deducciones manuales no duplican cotizaciones ni IRPF. Esta confirmación es una comprobación humana, no clasificación automática.

Agregación en céntimos: devengado = salarial + extrasalarial; deducciones = manuales + cuotas trabajador + retención; líquido simulado = devengado - deducciones; coste empresarial parcial = devengado + cuotas empresa. Se admite líquido negativo solo como resultado de diagnóstico, con advertencia; no es importe pagadero. No se distingue todavía retribución en especie, anticipos recuperados, otros costes, ni prorrateo. No se verifica cobertura contractual, adecuación al convenio o bases legales. Las bases y tipos de origen siguen siendo manuales y ficticios.

Cada cálculo conserva las revisiones y huellas de borrador, entradas, cotizaciones e IRPF, resultados, método, confirmación, actor y fecha. No se modifica ni elimina una revisión anterior. Cambios en los orígenes, cancelación, reapertura o reglas desactualizadas impiden guardar o marcan el cálculo histórico como desactualizado. No hay estado de aprobación, contabilización ni cierre de nómina todavía.

Pruebas API de concurrencia, cálculo exacto, rechazo de orígenes desactualizados e inmutabilidad; Chromium de circuito completo; integridad recalcula las sumas históricas. Pendiente ejecución CI. Incluye la corrección del editor salarial de Alfa 5, que guardaba pero no refrescaba la pantalla por cambio del contador de generación del modal. No fusionar hasta validar e integrar Alfa 5.

Próximos pasos: pagas extraordinarias y atrasos, incidencias, liquidaciones, revisión y cierre, recibos, contabilización, pagos y reglas oficiales verificadas. No utilizar con trabajadores reales.
