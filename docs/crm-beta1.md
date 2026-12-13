# CRM Beta 1 — seguridad e integridad

Rama de desarrollo separada del candidato Alfa 9. Versión y esquema 112 sin cambios. Primera entrega: ampliación del auditor offline de solo lectura (python integrity_report.py ruta/a/copia.sqlite3) con secuencias de política comercial, historial de equipos, coherencia de miembros y centros históricos, huella y contenido de instantáneas de previsiones, pertenencia empresarial de cohorte y consistencia aritmética mensual/trimestral/total. No se exige que los miembros históricos mantengan hoy sus permisos. El auditor no repara datos, no prueba autenticidad frente a un atacante capaz de reescribir todo el historial y no sustituye copias verificadas ni pruebas de autorización. Registra únicamente identificadores de incidencias. Pruebas de manipulación deliberada de una base temporal: huella incorrecta, cohorte inexistente con hash recalculado, secuencia de política alterada. Pendiente CI. Próximos controles: asignaciones, objetivos, campañas, trazabilidad financiera y cobertura de permisos.

## Historial de asignaciones y objetivos

Comprobación de secuencias, cambios no redundantes, pertenencia empresarial de oportunidad/cliente, existencia histórica de responsable dentro de la composición del equipo, motivos, mes válido y límites de objetivos. No se exige vigencia actual ni se pretende reconstruir permisos en el instante histórico, que no están versionados. Las bajas de miembros no son por sí mismas corrupción. Pruebas sobre responsable ajeno en asignación de oportunidad y cartera y objetivo con mes inválido; también se comprueban casos legítimos antes de alterar la copia de prueba. Pendiente CI.

## Marketing y comunicaciones

El auditor de solo lectura verifica secuencias y transiciones de campañas, rectificaciones exactas de costes, existencia de interacciones de atribución, destinatarios y evidencia documental de comunicaciones, incluido levantamiento de bloqueos. Pruebas unitarias de reglas válidas e inválidas. No verifica jurídicamente el consentimiento, no compara destinos históricos con datos de contacto actuales y no reconstruye cronología de interacciones ni correspondencia completa de destinatario y oportunidad. Pendiente CI.

## Integridad de ventas y orígenes financieros

Verifica historial de vinculación/revocación, cliente de la oportunidad, cadena presupuesto–pedido–albarán–borrador, centro y empresa de todos los eslabones, preparación de factura y sus fuentes, serie, documento externo y asiento contabilizado. Las facturas agrupadas son válidas si sus fuentes comparten cliente y empresa. No exige emisión, contabilización ni cobro de toda oportunidad; reutiliza las comprobaciones generales de asientos y cartera de tesorería. Verifica la correspondencia de solicitudes idempotentes de presupuesto con el primer vínculo y el formato de su huella; no reconstruye un payload que no se conserva. Pruebas de reglas en memoria y auditoría de flujos legítimos de ventas/presupuestos. Pendiente CI.
