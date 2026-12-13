# ERP360 0.9.0-alpha.12 — Asignación contable por concepto
Esquema 84. Propuestas de ensayo, no asientos reales. Exclusivamente datos sintéticos.

En Nóminas > Cálculo integrado > Propuesta contable > Preparar propuesta, asignar una cuenta activa a cada concepto salarial, extrasalarial y deducción manual. Las cotizaciones, retención y líquido se presentan como partidas independientes. El servidor obtiene los conceptos de la revisión exacta de entradas, verifica los totales y exige una asignación completa. No se asignan cuentas automáticamente. Se guardan código, identidad y naturaleza de concepto, cuenta y revisión, importe y huella del cálculo. Las propuestas anteriores permanecen consultables y el informe de integridad reconstruye ambos formatos. El API anterior sigue aceptando propuestas agrupadas por compatibilidad; la interfaz nueva usa el método synthetic_accounting_v2. No se considera una propuesta agrupada equivalente a una revisión individual.

La migración incrementa el esquema sin crear tablas adicionales. Realizar copia previa; no abrir con versiones anteriores. No se modifica el diario, la tesorería ni el cálculo salarial. No se incluye configuración persistente de reglas por concepto, reparto por centros, aprobación ni validación legal. Próxima fase: revisión y cierre de nóminas con segregación de funciones.

Pruebas de API, concurrencia, integridad, compatibilidad histórica, múltiples conceptos, deducciones y navegador. Ejecución CI pendiente.
