# ERP360 0.9.0-alpha.14 — Remesas salariales de ensayo
Esquema 86. Exclusivamente datos sintéticos. No genera órdenes bancarias, transferencias, asientos ni saldos de tesorería.

Desde Nóminas > Borradores > Remesas salariales, seleccionar mes, cuenta bancaria general de tesorería, fecha prevista, código y hasta 100 nóminas cerradas con líquido positivo. Se verifican revisiones y huellas de cierre, cálculo y propuesta; la reserva exclusiva impide incluir una nómina en dos remesas no canceladas. Se conserva código de trabajador, importe y referencias de aprobación, no IBAN ni nombre del beneficiario. Se requiere lectura de Nóminas y escritura de Tesorería para preparar.

Otro usuario con escritura de Tesorería y Aprobación de nóminas, y lectura de Nóminas, autoriza tras revalidar cuenta bancaria, fecha e importes. La cancelación de una remesa autorizada exige igualmente otro responsable. Cancelar libera las reservas, conserva el historial y no revierte pagos, pues no existen. Exportación JSON interna de remesas autorizadas, marcada como ensayo, no SEPA ni formato aceptable por entidades bancarias. No transmite datos a bancos. No se consulta el expediente privado del trabajador.

Pendiente: datos bancarios protegidos y verificados, reparto por centros, XML ISO 20022 pain.001 validado, firma o canal bancario, conciliación con extractos, gestión de pagos parciales, rectificación y validación comercial. No usar con datos reales. Pruebas API e integridad incorporadas; ejecución CI y recorrido específico en navegador pendientes. Copia de seguridad antes de migrar.
