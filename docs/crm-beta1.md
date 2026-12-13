# CRM Beta 1 — seguridad e integridad

Rama de desarrollo separada del candidato Alfa 9. Versión y esquema 112 sin cambios. Primera entrega: ampliación del auditor offline de solo lectura (python integrity_report.py ruta/a/copia.sqlite3) con secuencias de política comercial, historial de equipos, coherencia de miembros y centros históricos, huella y contenido de instantáneas de previsiones, pertenencia empresarial de cohorte y consistencia aritmética mensual/trimestral/total. No se exige que los miembros históricos mantengan hoy sus permisos. El auditor no repara datos, no prueba autenticidad frente a un atacante capaz de reescribir todo el historial y no sustituye copias verificadas ni pruebas de autorización. Registra únicamente identificadores de incidencias. Pruebas de manipulación deliberada de una base temporal: huella incorrecta, cohorte inexistente con hash recalculado, secuencia de política alterada. Pendiente CI. Próximos controles: asignaciones, objetivos, campañas, trazabilidad financiera y cobertura de permisos.

## Historial de asignaciones y objetivos

Comprobación de secuencias, cambios no redundantes, pertenencia empresarial de oportunidad/cliente, existencia histórica de responsable dentro de la composición del equipo, motivos, mes válido y límites de objetivos. No se exige vigencia actual ni se pretende reconstruir permisos en el instante histórico, que no están versionados. Las bajas de miembros no son por sí mismas corrupción. Pruebas sobre responsable ajeno en asignación de oportunidad y cartera y objetivo con mes inválido; también se comprueban casos legítimos antes de alterar la copia de prueba. Pendiente CI.

## Marketing y comunicaciones

El auditor de solo lectura verifica secuencias y transiciones de campañas, rectificaciones exactas de costes, existencia de interacciones de atribución, destinatarios y evidencia documental de comunicaciones, incluido levantamiento de bloqueos. Pruebas unitarias de reglas válidas e inválidas. No verifica jurídicamente el consentimiento, no compara destinos históricos con datos de contacto actuales y no reconstruye cronología de interacciones ni correspondencia completa de destinatario y oportunidad. Pendiente CI.

## Integridad de ventas y orígenes financieros

Verifica historial de vinculación/revocación, cliente de la oportunidad, cadena presupuesto–pedido–albarán–borrador, centro y empresa de todos los eslabones, preparación de factura y sus fuentes, serie, documento externo y asiento contabilizado. Las facturas agrupadas son válidas si sus fuentes comparten cliente y empresa. No exige emisión, contabilización ni cobro de toda oportunidad; reutiliza las comprobaciones generales de asientos y cartera de tesorería. Verifica la correspondencia de solicitudes idempotentes de presupuesto con el primer vínculo y el formato de su huella; no reconstruye un payload que no se conserva. Pruebas de reglas en memoria y auditoría de flujos legítimos de ventas/presupuestos. Pendiente CI.

## Matriz de autorización transversal

Pruebas API de retirada individual de permisos en la misma sesión, acceso global frente a asignado, administrador de plataforma sin pertenencia, empresa ajena y retirada de membresía. Cubren cuadro de mando, previsiones actuales/históricas, sus PDF/XLSX, catálogo de presupuestos, rentabilidad e informe integrado. Se verifica que las respuestas denegadas no incluyen cabecera de descarga; permisos de facturación, contabilidad, tesorería y almacén se amplían y revocan sobre una cadena con factura contabilizada y cobro real. El revisor presupuestario requiere también CRM/clientes para acceder a las comparaciones comerciales. No modifica la política de permisos ni acredita seguridad frente a todos los ataques; pendiente CI y prueba específica de revocación concurrente durante exportación.

## Concurrencia y revocación durante exportación

Prueba sincronizada mediante eventos en el punto de renderizado de PDF del cuadro de mando y XLSX de previsión: se retira el permiso CRM después de la lectura y antes de la revalidación de salida. Debe devolver 403 sin cabecera de descarga ni evento de exportación; tras restaurar permisos, se comprueba la descarga y su auditoría. Dos usuarios editan simultáneamente la misma revisión de oportunidad: solo una revisión nueva, la otra solicitud 409. Dos sesiones solicitan el mismo presupuesto con idéntica clave: una creación y una repetición con el mismo identificador. No son pruebas de carga ni garantizan revocar bytes ya entregados. Sin cambios de esquema ni de política de acceso. Pendiente CI.

## Candidato de versión

El commit `6bb9217f89c6bbf3c3a08daebb1aeacf5d3610b7` superó los cinco trabajos de CI, con 545 pruebas ([49148567204](https://github.com/atreyu1968/Erp360/actions/runs/49148567204)). Se prepara la versión `0.11.0-beta.1`, esquema 112 sin migración nueva. Pendiente regresión del incremento de versión antes de integrar. No constituye certificación de seguridad ni autorización de uso productivo.
