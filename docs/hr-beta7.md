# ERP360 0.8.0-beta.7 — Auditoría técnica de RRHH
Esquema 73 (sin cambio estructural). Solo datos sintéticos. No es una certificación ni una autorización de producción.

## Pruebas reproducibles
Desde la raíz, con dependencias de desarrollo instaladas:
`python -m unittest discover -s tests -p test_hr_capacity.py -v`
El escenario prepara dos empresas, dos centros por empresa, 50 trabajadores por empresa, 20 jornadas de ocho horas y cuatro eventos por jornada: 8000 fichajes. Los datos se insertan como fixture controlada, no como prueba de carga de escrituras HTTP. Ejecuta 16 consultas HTTP de informes con hasta ocho lectores concurrentes, verifica sumas y aislamiento, y dos peticiones concurrentes de cierre (solo una debe prosperar). Emite HR_CAPACITY con tiempos observados en el entorno de ejecución. No hay umbral de latencia de producción ni extrapolación a grandes plantillas.
Se genera una copia consistente mediante SQLite backup y una segunda copia restaurada en un directorio temporal; se verifican integridad, volumen de fichajes, expediente cifrado, PDF cifrado y cierre. No se toca ninguna base real.

## Recuperación de una copia
Detener el acceso a la copia de ensayo y conservar la original. Restaurar en una ruta distinta con permisos restrictivos y la versión de aplicación compatible. Con la clave externa correcta configurada mediante ERP_HR_KEY_FILE, ejecutar:
`python hr_recovery.py /ruta/absoluta/copia-restaurada.sqlite3`
La herramienta abre en solo lectura, ejecuta el informe estructural general y autentica los registros privados, PDF y semillas MFA existentes; comprueba el SHA-256 y metadatos de cierres. Devuelve únicamente cantidades y esquema. Una copia sin clave vinculada ni contenido cifrado no necesita clave. Debe ejecutarse sobre una copia estable sin modificaciones concurrentes, pues realiza dos lecturas independientes. No sustituye una restauración operativa completa con usuarios reales, no rota claves y no garantiza que las copias originales sean invulnerables.

## Dependencias
Se añade un trabajo CI de pip-audit para requirements.txt, sin excepciones automáticas. Los resultados dependen del catálogo de vulnerabilidades y de la resolución de paquetes en la ejecución. Los resultados no se anticipan ni equivalen a revisión de código, pentest o certificación.

## Barreras antes de producción
MFA administrativo y pruebas completas del portal; recuperación de cuentas, permisos específicos y segregación; análisis antimalware; rotación y custodia externa de claves; política de conservación y borrado legal; rectificaciones de fichajes omitidos y reversión; sesiones que cruzan cierres; calendarios y convenios; pruebas físicas Android/iOS; auditoría independiente de seguridad y pruebas de infraestructura comercial. Los informes dinámicos pueden diferir de instantáneas cerradas por cambios de planificación, contratos y ausencias. Mantener production_ready=false. No introducir datos reales.

## Próxima versión 0.9
Diseñar nóminas en laboratorio con conceptos salariales versionados, importes en céntimos y reglas de redondeo explícitas, parámetros por vigencia, trazabilidad al contrato y a revisión de jornada, validación previa a cálculo, estados borrador/calculado/revisado/cerrado, historial inmutable y separación entre cálculo y contabilización. No inferir bases legales, retenciones, convenios ni liquidaciones oficiales a partir de los datos de jornada. Las reglas legales deberán contrastarse con fuentes oficiales vigentes antes de implementarlas.
