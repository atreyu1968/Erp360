# ERP360 0.9.0-alpha.13 — Revisión, aprobación y cierre de nóminas
Esquema 85. Solo datos sintéticos. No autoriza pagos, contabilización ni cumplimiento laboral o fiscal.

Desde Nóminas > Cálculo integrado > Revisión y cierre. Se exige cálculo vigente y propuesta individual v2, cuentas activas y conciliación. El técnico con escritura en Nóminas y lectura contable presenta. Otro usuario con lectura de Nóminas y Contabilidad y escritura en Aprobación de nóminas puede devolver, aprobar o cerrar. Quien preparó el cálculo o propuesta no puede aprobar ni cerrar, incluso siendo administrador. El cierre puede realizarlo el mismo revisor independiente. Las cuentas administradoras tienen permisos por defecto; el resto requiere concesión explícita del nuevo permiso.

Cada decisión requiere motivo y revisiones exactas, conserva responsable, fecha, huella y estado en historial inmutable. Durante revisión, aprobación y cierre se bloquean escrituras de entradas, simulaciones, cálculo, estimaciones, propuesta, cancelación y reapertura de jornada del mes. La devolución libera el bloqueo si no existen otros borradores bloqueados en ese mes. Antes de aprobar y cerrar se vuelven a verificar los orígenes y cuentas. Los cambios de catálogo pueden invalidar la vigencia, sin alterar la instantánea histórica. Una nómina cerrada no puede reabrirse en esta versión: la rectificación controlada será una fase posterior. Probar únicamente en bases descartables y realizar copia antes de migrar.

Se mantiene el diario y tesorería sin cambios. No hay aprobación masiva, firma, notificación ni remesa salarial. La autorización es interna y de ensayo, no una aprobación laboral oficial.

Pruebas de API: roles, separación de actores, concurrencia, bloqueo, devolución y cierre. Informe de integridad: reconstrucción de instantáneas y secuencia. Interfaz incorporada; falta validar el recorrido nuevo en Chromium y la ejecución CI.
