# ERP360 0.9.0-alpha.9 — Finiquitos y liquidaciones
Esquema 82. Exclusivamente datos ficticios. No constituye recibo de saldo y finiquito, reconocimiento de deuda, cálculo legal de indemnización ni autorización de pago.

## Operativa
En un borrador activo con cierre vigente, abrir Finiquito e indemnización. Se exige un evento de extinción registrado en el historial del contrato del trabajador, con fecha efectiva dentro del mes del borrador. El módulo no extingue contratos ni presume que la extinción sea jurídicamente válida. Un vencimiento previsto sin evento de extinción no es suficiente.

Introducir salario pendiente, pagas pendientes, otros conceptos pendientes, días de vacaciones pendientes (hasta dos decimales) y valor diario, deducciones manuales e indemnización manual independiente. Los importes se expresan en euros en la interfaz y se guardan en céntimos enteros. Las vacaciones se estiman multiplicando días por valor diario, redondeando al céntimo. Finiquito bruto = salarios + pagas + otros + vacaciones; saldo estimado = bruto - deducciones; estimación conjunta = saldo + indemnización. Un saldo negativo es un diagnóstico, no autoriza descuentos. No se determina automáticamente el derecho a vacaciones, la cuantía indemnizatoria, el tratamiento fiscal o la cotización. Confirmar que no se repiten importes ya liquidados; es una comprobación humana, no conciliación automática.

Cada revisión conserva parámetros, resultado, vínculo al evento contractual, huella del borrador, huella propia, responsable y fecha. No se modifica el histórico. La reapertura del cierre o cancelación bloquea nuevas revisiones. No se modifica el cálculo ordinario, no se genera documento oficial, deuda, asiento, transferencia ni comunicación. El sistema todavía admite estimaciones históricas en diferentes borradores cancelados del mismo contrato, sin reconciliación de liquidaciones definitivas.

## Validación y dependencias
Pruebas API de ausencia de extinción, revisión, importes, vacaciones fraccionadas, separación de indemnización, confirmación, concurrencia, aislamiento, histórico y bloqueo por reapertura. Chromium comprueba acceso y bloqueo sin extinción; el circuito completo de guardado por navegador queda pendiente. El informe de integridad recalcula las estimaciones. La corrección de Alfa 8 mueve su registro al final de las migraciones de nóminas, después de las tablas requeridas; no fusionar hasta confirmar su CI y la de Alfa 9.

## Pendientes
Reglas legales por causa de extinción, convenio, antigüedad y períodos, vacaciones y pagas devengadas, deducciones y cotizaciones, regularizaciones fiscales, conciliación con nóminas históricas, revisión y cierre, documentos y firma, pagos y contabilización. Contrastar fuentes oficiales vigentes antes de aplicar normas. No usar datos reales.
