# ERP360 0.9.0-alpha.1 — Preparación de nóminas
Esquema 74. Exclusivamente datos sintéticos. No calcula nóminas ni genera documentos oficiales.

## Uso
El menú Nóminas tiene permiso independiente nominas (ninguno por defecto en perfiles no administrativos). Consultar mes; crear borrador seleccionando trabajador incluido en la instantánea del cierre vigente y un contrato registrado de ese trabajador. No se determina automáticamente la vigencia legal del contrato; se conserva su selección explícita y su historial conocido en el momento de preparar el borrador. Cada trabajador y mes admite un borrador activo, no se gestionan contratos simultáneos todavía.

La instantánea conserva código y nombre, minutos previstos, segundos efectivos, diferencia, días naturales de ausencia aprobada, contrato e historial, revisión y huella del cierre, moneda EUR y estado sin cálculo. Se guarda en claro como los datos operativos; no incluye expediente confidencial. El cierre debe estar vigente al crear el borrador. Si se reabre el mes, el origen se marca desactualizado. Cancelar permite crear otro borrador y conserva el anterior; el registro original es inmutable. La huella comprueba integridad, no es firma. No se genera deuda, pago, asiento, recibo ni presentación.

## Dependencia de Beta 7
La primera auditoría de dependencias informó de vulnerabilidades en lxml, cryptography y Starlette. La rama de auditoría incorpora actualización de paquetes y nueva ejecución completa; no fusionar 0.9 antes de validar y fusionar Beta 7. No se omiten avisos del auditor.

## Siguientes incrementos
Catálogo salarial versionado, cuantías en céntimos, reglas de devengo y deducción, parámetros por vigencia con fuentes oficiales, convenios, cálculo reproducible, revisión, cierre y publicación, contabilización y remesas. No introducir porcentajes legales sin verificación. No inferir remuneración ni horas extraordinarias a partir de diferencias de jornada. Quedan pendientes auditoría de seguridad independiente, validación normativa, protección de datos, recuperación de credenciales, reglas salariales y pruebas de producción.
