# ERP360 0.9.0-alpha.11 — Propuestas contables de nómina
Esquema 83. Exclusivamente datos sintéticos. No contabiliza ni genera obligaciones reales.

Desde Cálculo integrado, abrir Propuesta contable. Requiere permisos de Nóminas y Contabilidad, ambos de escritura para guardar. El cálculo debe ser vigente, con orígenes válidos y líquido no negativo. Seleccionar una cuenta activa de la empresa para cada partida no nula y confirmar la asignación. Se verifican revisiones de cálculo y cuentas. No hay asignaciones automáticas: los conceptos extrasalariales y deducciones manuales agrupados requieren revisión de su naturaleza, y una cuenta agrupada puede no ser adecuada para todos ellos.

Debe: retribuciones salariales, extrasalariales y cotización empresarial. Haber: cuotas trabajador más empresa, retención, deducciones manuales y líquido. Se omiten partidas cero. Se exige igualdad de totales en céntimos. La propuesta conserva cuentas, importes, revisión y huella del cálculo, responsable y fecha, con historial inmutable. Un cambio de cuenta, cálculo u origen señala desactualización. No genera asientos en journal_entries ni modifica saldos, tesorería o libros oficiales. No incluye finiquitos, pagos, anticipos individualizados ni imputación por centros.

Pruebas API de equilibrio, concurrencia, aislamiento, permisos, revisiones y ausencia de movimientos en diario; Chromium de asignación y guardado; informe de integridad recalcula las partidas. Pendiente CI. Alfa 10 integrada; esta rama mantiene su implementación PDF.

Antes de contabilizar: cálculo legal verificado, aprobación y cierre de nómina, asignación individual por concepto, revisión de cuentas, comprobación de ejercicio y período contable, segregación de funciones, control de duplicados y reversión. No usar datos reales.
