# ERP360 0.9.0-alpha.7 — Pagas extraordinarias y atrasos
Esquema 80. Solo datos ficticios. Estimaciones independientes, no nóminas complementarias ni liquidaciones oficiales.

## Operativa
Abrir un borrador activo con cierre vigente y elegir Pagas y atrasos. Estimar una paga con período de devengo inclusivo de hasta 366 días, días computables manuales y cuantía íntegra en euros. La modalidad separada o prorrateada es descriptiva: no distribuye la paga entre nóminas. El período debe terminar como máximo al fin del mes del borrador. Importe estimado = cuantía íntegra × días computables / días naturales del período.

Para atrasos, indicar un mes de origen anterior al borrador, importes mensuales anterior y revisado, días computables manuales y referencia ficticia. Diferencia estimada = (importe revisado - anterior) × días computables / días naturales del mes. Se conservan diferencias positivas, cero o negativas; una diferencia negativa no autoriza descontarla del salario. Redondeo técnico al céntimo, mitad alejándose de cero. No se afirma que estas fórmulas o criterios sean jurídicamente aplicables a todos los convenios.

Se admite una estimación por intervalo idéntico de paga (independiente de modalidad) y una por mes de atrasos dentro de una revisión. No existe aún control de solapamiento parcial ni reconciliación entre borradores. Máximo 60 líneas por revisión. Para corregir una línea, retirarla y crear otra. Las referencias son manuales y no están vinculadas automáticamente a una tabla salarial o nómina anterior.

Cada revisión conserva parámetros, resultados, origen, huella SHA-256, actor y fecha. No se sobrescribe el histórico. Reapertura del cierre o cancelación impiden nuevas revisiones. Las estimaciones no modifican conceptos, cuotas, retenciones ni cálculo integrado; esto evita duplicación automática. No trasladar sin revisar si el concepto está ya incluido. No genera pagos ni contabilización.

## Validación
Pruebas API de días, importes, redondeo firmado, duplicados exactos, concurrencia, aislamiento, conservación histórica, y no modificación del cálculo integrado. Chromium de paga proporcional. Verificación de integridad recalcula las estimaciones. Pendiente ejecución CI.

## Pendientes
Devengo y prorrateo contractual automáticos por convenio, vinculación con revisiones salariales y nóminas históricas, meses incompletos, prevención de solapamientos, conciliación de importes incorporados, cotización e IRPF de atrasos, nóminas complementarias, aprobación, cierre, contabilización y pago. Contrastar las reglas legales con fuentes oficiales antes de explotación. No usar datos reales.
