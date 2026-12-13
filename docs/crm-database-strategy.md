# Decisión técnica: persistencia local y servidor empresarial

Estado: decisión de producto aprobada el 13/12/2026. Finalizar ERP360 Local con SQLite antes de iniciar Enterprise. PostgreSQL no está implementado.

## Decisión de producto

Mantener SQLite como motor soportado, con fichero en almacenamiento local del servidor y acceso de terminales mediante la API. No compartir el fichero SQLite por SMB/NFS como alternativa a la API. Las pruebas reducidas verifican integridad, no capacidad industrial.

## Dependencias identificadas en código

- app.py: sqlite3.Row, parámetros posicionales ?, lastrowid, PRAGMA foreign_keys/busy_timeout/journal_mode/user_version, executescript, BEGIN IMMEDIATE.
- extension.py y migraciones encadenadas: DDL SQLite, revisión mediante PRAGMA y migración incremental.
- crm_teams.py: json_each para asignaciones por lote y JSON de miembros.
- crm_opportunities.py: triggers de historial inmutable, RAISE(ABORT), índice parcial de cierres.
- integrity_report.py: apertura mode=ro y PRAGMA integrity_check/foreign_key_check.
- crm_benchmark.py: trazado de sentencias mediante set_trace_callback y base temporal.

No basta con cambiar la cadena de conexión. PostgreSQL requiere adaptar secuencias/RETURNING, parámetros, filas, expresiones JSON, DDL, triggers, manejo de excepciones y aislamiento. BEGIN IMMEDIATE no equivale a BEGIN en PostgreSQL: las secuencias de revisiones, numeración contable y existencias necesitan bloqueos explícitos o transacciones serializables con política de reintento idempotente.

## Plan futuro, posterior al lanzamiento Local

1. Inventario completo y pruebas de contrato de la capa de persistencia; preservar enteros monetarios, claves de empresa y protección de historiales.
2. Adaptador SQLite sin cambios funcionales; posteriormente adaptador PostgreSQL experimental. No traducir SQL mediante sustitución global de caracteres.
3. Migraciones nativas PostgreSQL y restauración en entorno desechable. Verificar conteos, claves foráneas, saldos, numeración y hashes de registros. Mantener el origen intacto.
4. Regresión de ambos motores: permisos, concurrencia, contabilidad, almacén, nóminas, fiscalidad, copias, restauración y reversión. No declarar soporte antes de pruebas de equivalencia.
5. Ensayo en servidor real, con clientes por red, mezcla representativa de operaciones y backups. Definir SLO acordados con usuarios, p95/p99, tasa de errores, recuperación y crecimiento de datos.

## Criterios de decisión

Priorizar PostgreSQL si la carga real presenta BUSY/LOCKED persistentes, latencias incompatibles con SLO, múltiples procesos escritores o requisitos de alta disponibilidad y administración centralizada. Cualquier pérdida de integridad, cruce de empresas o duplicado documental bloquea la publicación independientemente de la velocidad. No se establece un número universal de usuarios soportados a partir de seis escrituras.

El soporte dual requiere pruebas y mantenimiento de ambos motores. No se migra una base de clientes durante esta beta. El esquema actual se mantiene en 112.

## Orden de ejecución aprobado

No se introduce un segundo motor, adaptador PostgreSQL ni migración de clientes como condición de la versión Local. Primero se completa y valida la edición comercial Local, incluyendo funcionamiento multiempresa y multiusuario por API, instalación y actualizaciones, copias y restauración, seguridad, fiscalidad y documentación. Enterprise será un proyecto posterior, con su propia planificación, rama de desarrollo y criterios de aceptación. Se conserva el inventario de dependencias como referencia futura, sin comprometer calendario ni prometer equivalencia automática.
