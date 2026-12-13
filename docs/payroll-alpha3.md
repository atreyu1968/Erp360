# ERP360 0.9.0-alpha.3 — Convenios y tablas salariales
Esquema 76. Exclusivamente datos sintéticos. No determina el convenio legal aplicable.

## Operativa
Nóminas → Convenios y tablas. Registrar convenio por empresa con código interno, denominación y ámbito (estatal, autonómico, provincial o empresa). Cada grupo admite versiones con vigencia el primer día de un mes y fecha estrictamente posterior a versiones previas. Registrar salario base mensual de referencia en céntimos, minutos anuales, número de pagas (12–24 como rango técnico de esta versión) y referencia textual a la fuente. No se consultan ni certifican automáticamente publicaciones oficiales; usar referencias ficticias durante el laboratorio. Las definiciones, tablas y asignaciones son inmutables mediante la aplicación.

En un borrador de nómina, Convenio de referencia permite consultar y asignar un convenio y grupo al contrato registrado mediante el identificador que muestra el catálogo. Cada asignación exige una tabla vigente y una fecha posterior a asignaciones anteriores. Se admite una asignación de referencia por contrato a una fecha; no se valida la cobertura legal, la duración contractual ni la concurrencia de convenios. El acceso requiere permiso nominas y pertenencia a la empresa.

La consulta resuelve la asignación y tabla vigentes al primer día del mes del borrador. Es una referencia dinámica: una nueva versión con efectos retroactivos puede cambiar la consulta, pero no modifica el borrador ni sus importes manuales guardados. No se prorratea salario, no se calculan complementos, antigüedad, pagas, atrasos ni cotizaciones. Los datos no están verificados jurídicamente ni se generan documentos oficiales.

## Validación
Pruebas de API de vigencia, duplicados, céntimos, asignación, aislamiento e inmutabilidad; Chromium de registro de convenio y tabla. Pendiente ejecución completa. No fusionar antes de validar Alfa 2 y esta rama.

## Siguientes pasos
Registrar parámetros legales de cotización por fecha, fuente y régimen, separar aportación de trabajador y empresa, admitir límites de base, preservar reglas y versiones de referencia en futuras instantáneas de cálculo. Contrastar las reglas legales con fuentes oficiales antes de habilitar cálculo. Pendientes tablas por concepto, cambios intramensuales, prorrateo, importación oficial, revisión de cobertura y seguridad de producción.
