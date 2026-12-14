# ERP360 Update Center — laboratorio, fase 1

Base de desarrollo: candidato Local 0.11.0-beta.2 (SQLite 112), rama congelada c777fc542c96ab6bcb59a80c095428148518b7c8. Esta rama no se fusiona ni altera la aceptación de dicho candidato. No es un actualizador de producción.

## Verificación offline
`update_center.py` verifica un sobre JSON de formato 1 con payload y firma Ed25519 (base64 canónico). Dominio de firma separado ERP360-LOCAL-UPDATE-V1 seguido de NUL y JSON ASCII canónico ordenado, sin espacios. No reutilizar claves de licencias. La clave pública PEM y su huella SHA-256 DER SPKI proceden de una fuente de confianza independiente. No hay clave de producción ni herramienta de emisión en este prototipo.

Payload: format=1, product=ERP360 Local, channel=stable, sequence entero positivo, version final x.y.z, source_commit SHA-1 Git de 40 caracteres, published_on y expires_on UTC inclusivos (vigencia máxima: diferencia 90 días), min_schema, max_schema, target_schema y tres paquetes con edition, filename, bytes, sha256. Los nombres se derivan de versión y edición. Versiones instaladas x.y.z o alpha/beta/rc numeradas; no se aceptan otros formatos. La secuencia debe superar un suelo suministrado por el operador; debe persistirse de forma segura antes de integrar este módulo. La fecha local no es reloj de confianza. Firma y hash no equivalen a Authenticode.

Ejemplo de uso conceptual (los archivos, huella y estado deben proceder de un laboratorio autorizado; no se distribuye manifiesto comercial):

```powershell
python update_center.py --manifest manifiesto.json --key update-public.pem --fingerprint HUELLA_SHA256 --installed-version 0.11.0-beta.2 --installed-schema 112 --last-sequence 0 --folder C:\ERP360-Lab --edition offline
```

La función verify_package recibe exclusivamente el payload ya verificado por verify; no es una API de autorización independiente. Usar directorios privados locales sin escritores no fiables; no se garantiza resistencia a sustitución después de verificar ni frente al administrador del host. No ejecuta archivos, no extrae ZIP, no conecta a red, no toca SQLite ni guarda estado. El campo installation_authorized siempre es false. El código no verifica licencias de uso ni autoriza una versión por sí mismo.

## Fases siguientes
1. Pruebas aisladas Linux/Windows y revisión de errores; no fusionar por éxito aislado.
2. Diseñar almacén de confianza y secuencia persistente, rotación y revocación, protección de reloj y recuperación de estado sin permitir rollback involuntario. Leer versión/esquema reales bajo bloqueo, no parámetros editables.
3. Diseñar staging local exclusivo, verificación Authenticode y editor autorizado, revalidación inmediata antes de uso, descarga limitada HTTPS opcional sin ejecución automática.
4. Integrar con deploy.py, parada cooperativa, copia verificada y migración ensayada; pruebas de fallo, restauración y conservación de claves y sesiones.
5. Interfaz de revisión y confirmación; pruebas físicas Windows. Nueva regresión consolidada sobre la revisión integrada, aprobación explícita. Sin clave privada ni certificado en repositorio o cliente. No iniciar Enterprise.

## Fase 2 — observación persistente bajo bloqueo (laboratorio)

`update_store.py` añade una herramienta CLI separada, aún no instalada por los paquetes ni incorporada a la interfaz. Requiere una raíz local existente, ERP360 detenido (incluidos procesos ajenos al supervisor) y base inicializada sin WAL, SHM ni journal pendientes. Rechaza enlaces/redirecciones en las carpetas de la raíz, release y datos, archivos de estado no regulares y el marcador de publicación incompleta. Usa el bloqueo de mantenimiento existente, lee active.json y PRAGMA user_version en SQLite inmutable de solo lectura y exige coincidencia. No verifica todavía integridad completa ni ejecuta el intérprete instalado.

Inicialización deliberada y única mientras exista el estado: suministrar clave pública de ensayo, huella obtenida independientemente y secuencia mínima conocida (no suponer 0 al recuperar una instalación). Ejemplo conceptual:

```powershell
python update_store.py initialize --target C:\ERP360-Lab --key update-public.pem --fingerprint HUELLA_SHA256 --sequence-floor 0 --confirm
python update_store.py inspect --target C:\ERP360-Lab --manifest manifiesto.json --folder C:\Paquetes-Lab --edition offline
```

El estado update-trust.json contiene clave pública, huella, canal, mayor secuencia verificada, digest SHA-256 del payload canónico con dominio, versión observada y fecha UTC. Publicación exclusiva inicial, sustitución atómica posterior con fsync del archivo temporal y bloqueo; no se garantiza durabilidad frente a pérdida eléctrica o sistemas de archivos no locales. No se avanza si falla la firma, compatibilidad o comprobación de bytes. Se permite reintentar el mismo payload de una secuencia ya verificada; se rechaza una secuencia inferior, reutilización con payload distinto, retroceso de versión observada o fecha anterior a la última observación. La secuencia registrada es de observación, no confirmación de instalación. El resultado conserva installed=false e installation_authorized=false. No hay comando de reset, sustitución de clave ni avance manual posterior.

**Límites:** el estado está en el disco controlado por el cliente, no en hardware seguro. ACL restrictivas, copia y restauración conjunta y procedimiento de recuperación del máximo observado son imprescindibles; un administrador capaz de borrar o reemplazar el estado puede eludir el control. No confundir la comprobación de fecha local con tiempo autenticado. Recuperación del estado perdido, revocación y rotación de claves con transición firmada, detección de reloj adelantado, ancla de producción, staging protegido y Authenticode siguen pendientes. No habilitar producción, integración automática ni descarga. Los paquetes y el manifiesto se leen desde ubicaciones de confianza sin escritores concurrentes; no constituye una autorización para ejecutar después de una inspección.

## Fase 3 — rotación planificada de la clave de actualización

`update_rotation.py` requiere un documento JSON de transición, una huella nueva obtenida de forma independiente y confirmación explícita. No es recuperación de emergencia ante compromiso o pérdida de la clave anterior. Las dos claves privadas se mantienen fuera del cliente y del repositorio. La clave nueva se incluye solo en forma pública PEM.

El sobre contiene exactamente payload, previous_signature y next_signature. El payload contiene format=1, product=ERP360 Local, channel=stable, sequence, previous_fingerprint, next_fingerprint, next_public_key, published_on y expires_on. Ambas firmas Ed25519 se calculan sobre el mismo JSON canónico ASCII ordenado y prefijado por ERP360-LOCAL-KEY-ROTATION-V1 y un byte NUL. Se exige que la clave anterior coincida con el estado local, que la nueva coincida con la huella obtenida independientemente, secuencia global estrictamente mayor, vigencia UTC inclusiva con diferencia máxima de 30 días y ausencia de retroceso de fecha. No firmar con claves de licencias.

Ejemplo de laboratorio (no se entregan documentos firmados de producción):

```powershell
python update_rotation.py --target C:\ERP360-Lab --document transicion.json --fingerprint HUELLA_NUEVA_VERIFICADA --confirm
```

La transición usa el mismo bloqueo de mantenimiento, comprueba la instalación detenida y publica el estado en una sola sustitución atómica. Migra el formato local 1 a 2; conserva la máxima versión observada, consume una secuencia y anula el digest del manifiesto anterior. El próximo manifiesto necesita una secuencia mayor y no puede tener versión inferior a la ya observada. Se retiran las huellas anteriores (máximo 64 transiciones; no se recorta ni se restablece automáticamente el historial). Una clave retirada no puede volver a usarse, incluso con dos firmas válidas. Las claves antiguas no verifican paquetes posteriores. No se toca la base de datos ni se instala nada.

**Limitaciones y decisiones pendientes:** el historial protege frente a repetición dentro de un estado local intacto; no protege frente a restauración maliciosa o borrado del propio estado, compromiso del equipo, ni sustitución coordinada de todas las fuentes de confianza. Una transición doblemente firmada no resuelve el compromiso de la clave anterior: un atacante que la controle puede generar otra. Por ello se exige huella externa y canal de confianza independiente. La recuperación de emergencia necesita una autoridad de recuperación independiente fijada previamente y política específica de revocación; no existe todavía. Tampoco hay revocación inmediata en equipos desconectados. No incluir estas herramientas en el instalador hasta revisión integrada y aprobación. Mantener el candidato original intacto.

## Fase 4A — preparación local de paquetes

`update_staging.py` añade una herramienta CLI de laboratorio. No descarga, extrae, ejecuta ni instala ningún paquete. No verifica Authenticode. Requiere instalación detenida, confianza previamente fijada, origen local sin enlaces/redirecciones y confirmación explícita. Usar una raíz protegida por ACL y sin escritores no fiables; no publicar la carpeta por red. El directorio update-staging se crea con modo 0700 donde POSIX lo admite y los archivos con modo 0600; en Windows heredan ACL de la instalación, que deben revisarse externamente. No se afirma que se hayan impuesto ACL de Windows ni aislamiento frente al administrador del equipo.

```powershell
python update_staging.py stage --target C:\ERP360-Lab --manifest manifiesto.json --folder C:\Paquetes-Lab --edition offline --confirm
python update_staging.py recheck --target C:\ERP360-Lab --stage-id IDENTIFICADOR_DEVUELTO
```

Bajo el mismo bloqueo de mantenimiento, verifica firma, vigencia, compatibilidad y secuencia; crea un directorio exclusivo stage-*; copia como máximo el tamaño firmado (límite por archivo 2 GiB), calcula SHA-256, comprueba los metadatos de origen antes y después y fsync del archivo de destino. Verifica los bytes de destino independientemente, conserva el sobre firmado y un recibo ready.json. Solo entonces registra la observación persistente; no altera active.json ni SQLite. No sobrescribe intentos previos. Ante excepción intenta retirar únicamente la carpeta recién creada. Un corte eléctrico puede dejar residuos; el recibo no es autorización y la durabilidad de directorios no se garantiza. No hay limpieza/rotación automática, cuota global, descarga HTTP ni protección contra agotamiento de disco acumulado: controlar espacio y revisar residuos manualmente con ERP360 detenido. No eliminar datos ni copias para liberar espacio.

Recheck exige identificador de carpeta generado, tres archivos esperados, recibo coherente con la huella y observación vigente, firma válida en el momento de la comprobación, secuencia y digest actuales, compatibilidad real y hash de paquete recalculado. No depende del origen ni modifica el estado. Una observación posterior distinta, rotación de confianza o expiración invalida el intento anterior. El recibo local no se considera firmado ni de confianza por sí mismo. La comprobación es puntual y no evita que otro escritor modifique el archivo posteriormente. Todos los resultados mantienen installed=false, installation_authorized=false y authenticode_verified=false. Quedan pendientes revalidación ligada a ejecución bajo bloqueo, comprobación de editor Authenticode y sello temporal, ACL verificadas, copia preventiva, instalación/migración, recuperación, descarga HTTPS controlada y aceptación física. No integrar aún en los instaladores.

## Fase 4B — descarga HTTPS explícita

Herramienta experimental `update_download.py`, sin ejecución ni instalación. El operador selecciona un directorio HTTPS autorizado y confirma la descarga. No existe todavía servidor comercial, URL de producción fija ni consulta periódica. Funciona con servidores de red interna cuyo certificado y nombre sean de confianza para el runtime; no necesita publicar el ERP en Internet. El modo local de fase 4A sigue disponible sin red.

```powershell
python update_download.py --target C:\ERP360-Lab --origin https://actualizaciones.example.invalid/local/ --edition offline --confirm
```

El dominio .invalid es un marcador no operativo. Origen ASCII con nombre DNS/IPv4, puerto opcional y ruta simple; sin credenciales, parámetros, fragmentos, segmentos . o .. ni escapes. Se utiliza HTTPSConnection directa, TLS 1.2 como mínimo, verificación de CA y nombre predeterminada, sin excepciones inseguras, proxy automático, cookies ni redirecciones. No se envían datos de la empresa ni credenciales; el servidor puede registrar IP y nombre de archivo. El operador debe autorizar el destino y proteger su resolución DNS. No es una API para aceptar URLs de usuarios remotos.

Con el ERP detenido y bajo bloqueo de mantenimiento, se comprueba la instalación y confianza antes de conectar, se descarga manifest.json (máximo 64 KiB), se verifica firma/compatibilidad/fecha/secuencia antes de solicitar el nombre derivado del paquete. Solo HTTP 200, Content-Length único y positivo, sin Transfer-Encoding, Content-Range ni compresión; el paquete debe coincidir con tamaño firmado y límite 2 GiB. Se descarga por bloques de 64 KiB, se calcula SHA-256, se sincroniza el archivo y se vuelve a verificar el destino con el mismo procedimiento de staging. Se revalida la fecha al terminar. El estado solo avanza si termina la comprobación; los fallos retiran el intento nuevo cuando sea posible. No hay reanudación ni reintentos automáticos. No se interpreta el binario ni se extrae el ZIP.

Timeout de socket hasta 10 s y presupuesto de 300 s compartido comprobado entre operaciones de E/S; no es una garantía de plazo absoluto (DNS, handshake, cabeceras o llamadas bloqueantes pueden excederlo). El mantenimiento mantiene el bloqueo durante la descarga: planificar ventana y no arrancar el ERP. Pendientes: límite de almacenamiento total, gestión de residuos, endpoint de producción, pruebas de red real y rendimiento, ACL verificadas, plazo estricto con supervisor, Authenticode y autorización de ejecución. Pruebas TLS locales con certificado generado exclusivamente en ensayo; no reutilizar las claves. No integrar en el candidato original.

## Fase 5A — comprobación Authenticode y editor

`update_authenticode.py` ofrece una comprobación puntual de los instaladores EXE preparados. Requiere Windows, instalación detenida, estado de confianza vigente, identificador de preparación, huella SHA-256 del certificado de firma DER obtenida independientemente y confirmación explícita. No se admite un ZIP Portable en esta fase. No se utiliza el nombre textual del editor como prueba de identidad.

```powershell
python update_authenticode.py --target C:\ERP360-Lab --stage-id IDENTIFICADOR_DEVUELTO --publisher-sha256 HUELLA_CERTIFICADO_DER --confirm
```

Bajo bloqueo, revalida el manifiesto y el hash de paquete antes y después de consultar Windows. Ejecuta solamente PowerShell del sistema con programa fijo, sin perfiles y sin interpolar rutas en el código; pasa la ruta mediante variable de entorno y utiliza Get-AuthenticodeSignature -LiteralPath. Exige Status=Valid, SignatureType=Authenticode (rechaza Catalog), SHA-256 del certificado firmante igual a la huella autorizada y presencia de certificado de sellado temporal. No inicia el instalador ni escribe estado, no confía en un recibo como autorización. Consulta de plataforma con timeout de 60 s. Referencia oficial: https://learn.microsoft.com/es-es/powershell/module/microsoft.powershell.security/get-authenticodesignature.

La huella es del certificado completo (DER), distinta de la huella SPKI Ed25519 del manifiesto. Aún se introduce manualmente; se necesita una política de editor persistente y autorizada, renovación de certificados, verificación explícita de política de revocación y validación de firma y sello temporal con herramientas de producción. La presencia de TimeStamperCertificate no demuestra por sí sola el instante de firma ni sustituye dicha revisión. El resultado depende de la política de confianza de Windows; puede requerir conectividad para certificados/revocación. No se añade ni modifica ningún certificado del sistema, ni se promete revocación offline inmediata. Windows puede seleccionar una firma de catálogo cuando existen ambas: este prototipo la rechaza deliberadamente. La revalidación de bytes no impide cambios posteriores por escritores no confiables; ACL y ejecución ligada a bloqueo siguen pendientes.

Pruebas de política y flujo con informes simulados, además de consulta nativa de Windows sobre un archivo ficticio no firmado. La aceptación de instaladores verdaderos, con certificado de producción y sello temporal válido, todavía no está acreditada. No existe certificado comercial ni se cambia el candidato original. Mantener installed=false e installation_authorized=false.

## Fase 6A — copia preventiva y base de ensayo independiente

`update_preparation.py` añade una herramienta de laboratorio que prepara dos archivos de datos independientes, vinculados a una preparación de paquete vigente. Requiere ERP360 detenido, base cerrada sin WAL/SHM/journal pendientes, estado de confianza vigente, espacio suficiente para dos copias completas y confirmación explícita. No admite enlaces ni carpetas redirigidas en las rutas gestionadas. No arranca código del paquete ni modifica la base activa.

```powershell
python update_preparation.py prepare --target C:\ERP360-Lab --stage-id IDENTIFICADOR_DEVUELTO --confirm
python update_preparation.py recheck --target C:\ERP360-Lab --preparation-id IDENTIFICADOR_COPIA
```

Bajo bloqueo de mantenimiento, revalida el paquete y el manifiesto, registra versión/esquema de origen y destino, huellas de manifiesto, clave y paquete, secuencia y huella de la base activa. Crea una carpeta exclusiva backups/update-preparation/prep-* con preventive.sqlite3 (SQLite Backup API desde origen inmutable de solo lectura, modo DELETE en destino), rehearsal.sqlite3 (duplicado exclusivo verificado byte a byte) y preparation.json (recibo local). Comprueba esquema, PRAGMA integrity_check y foreign_key_check en ambas copias, inexistencia de auxiliares y que los tres archivos no sean alias del mismo fichero. Vuelve a verificar paquete y huella de la base activa antes de publicar el recibo. No modifica active.json ni update-trust.json. Si falla, intenta retirar únicamente el intento nuevo; no elimina anteriores. Un corte eléctrico puede dejar residuos sin recibo.

Recheck exige los tres archivos esperados, recibo coherente con la observación actual, firma y hash del paquete vigentes, misma base activa, dos copias independientes y hashes e integridad SQLite válidos. Si se registra otra transacción, cambia la confianza o la preparación caduca, hace falta una nueva preparación. Si se modifica rehearsal.sqlite3 deliberadamente para un ensayo futuro, deja de ser una línea base válida; no se sustituye la copia preventiva. Este recibo no está firmado y no prueba autenticidad frente a un administrador que controle todo el disco.

**Límites:** es una copia estructural, no una validación de integridad empresarial, descifrado de RRHH ni restauración completa. No se ejecuta ninguna migración real, no se consulta Authenticode en esta etapa y no se autoriza instalar. La futura fase debe comprobar integridad_report y hr_recovery con las claves externas, verificar la migración real sobre una nueva copia desechable y resolver el protocolo de retorno bajo bloqueo. Las copias contienen los datos de la empresa; proteger con ACL revisadas, cifrado de volumen y custodia, evitar exportación o sincronización no autorizada, establecer retención y copia externa. El programa no impone ACL Windows, cifrado ni cuota global. No eliminar copias anteriores automáticamente. Presupuesto de copia de 120 s comprobado por callback SQLite, no plazo absoluto de hashing, integridad o E/S. No se acredita resistencia a escritores ajenos al bloqueo, pérdida eléctrica ni manipulación del host. Probar solo datos sintéticos hasta completar la aceptación.

## Fase 6B — validación empresarial y RRHH de las copias

`update_business_validation.py` añade una comprobación puntual de ambas copias preparadas, con confirmación expresa y bloqueo de mantenimiento. Usa exclusivamente los verificadores de la versión **instalada y de confianza**, no código del paquete descargado. Ejecuta el intérprete instalado en modo aislado (-I) con programa fijo y argumentos de ruta; importa integrity_report y hr_recovery de la release activa. No ejecuta app.init, instalador ni migración. Cada copia debe superar los comprobadores existentes y coincidir con el esquema actual. hr_recovery vuelve a comprobar integridad empresarial, autentica y descifra internamente los registros privados, las versiones de documentos y semillas MFA existentes, y valida los cierres de periodo según sus reglas. Si hay información cifrada, la clave externa ERP_HR_KEY_FILE debe estar disponible con permisos apropiados. No se copia ni se imprime esa clave. No se habilita el laboratorio RRHH para validar.

```powershell
python update_business_validation.py --target C:\ERP360-Lab --preparation-id IDENTIFICADOR_COPIA --confirm
```

Antes y después se revalida la preparación, la confianza vigente, la firma y el hash del paquete, independencia y hashes de copias, base activa y versión/esquema instalados. Las salidas estándar y de error de los comprobadores se descartan para no revelar detalles de registros; el resultado solo contiene metadatos de preparación y banderas agregadas. Un fallo de comprobación, dependencia, clave ausente/incorrecta o timeout de 180 s por copia bloquea el resultado. No se guarda un recibo adicional ni se persiste una autorización: la comprobación es puntual y debe repetirse antes de cualquier ensayo posterior. No se altera SQLite activa, copias, estado de confianza o manifiesto de instalación; un comprobador que altere la copia es detectado por hash, pero no se afirma aislamiento frente a código instalado malicioso o procesos ajenos al bloqueo.

El alcance es el de los verificadores existentes, no una prueba exhaustiva de exactitud fiscal/laboral, autenticación real MFA, análisis de malware de PDFs ni cumplimiento legal. Los ensayos CI usan una base ERP real con datos sintéticos, registros privados y PDF cifrado creados por API, y los comprobadores reales de la release copiada; se sustituye únicamente la ruta del intérprete ficticio por el de CI. No se ha probado una instalación física del nuevo módulo, ni una migración o restauración real, ni se ha autorizado ejecutar un instalador. Siguen pendientes validación de migración, conservación de copia preventiva, recuperación controlada y aceptación.

## Fase 6C1 — ensayo sintético de migración

`update_migration_lab.py` verifica el procedimiento sobre una tercera copia temporal, nunca sobre la base activa, la copia preventiva o la línea base de ensayo. Solo admite el caso sintético 112 -> 113 con manifiesto vigente y confirmación específica. No representa una nueva versión ERP360 ni ejecuta código de un paquete recibido. El SQL fijo crea exclusivamente la tabla vacía erp360_lab_migration_probe y actualiza PRAGMA user_version a 113. No se admiten SQL, scripts ni rutas de código aportados por el operador.

```powershell
python update_migration_lab.py --target C:\ERP360-Lab --preparation-id IDENTIFICADOR_COPIA --confirm-synthetic
```

Bajo bloqueo, revalida la preparación y comprueba ambas copias con los verificadores de la release instalada y la clave RRHH externa cuando procede. Inventaría sqlite_master (incluidos índices, vistas, triggers y tablas internas) y los multiconjuntos de filas de cada tabla, con representación tipada de NULL, enteros, reales, texto y BLOB, huellas SHA-256 por fila ordenadas y agregadas por tabla; no depende del orden de lectura, conserva multiplicidad. Límite de un millón de filas totales, tablas virtuales no admitidas. La memoria y tiempo dependen del tamaño de cada fila y del número de registros; no es una auditoría de grandes bases ni compara rowid implícitos o estado externo no seleccionado. Los resultados solo exponen recuentos agregados, no valores ni hashes individuales. Rechaza cualquier cambio de objetos existentes, de contenido de tablas o adición diferente de la tabla fija vacía.

Crea una tercera copia exclusiva y temporal, comprueba independencia y hash, aplica el SQL fijo en transacción, verifica esquema, integridad SQLite y claves foráneas, compara los inventarios y vuelve a ejecutar los verificadores empresariales y RRHH de la **versión anterior** sobre el resultado. Revalida el paquete, las dos copias, base activa, release y vigencia antes de terminar. Descarta la tercera copia al salir, también ante excepción ordinaria. Un corte abrupto puede dejar residuos con datos sensibles; custodiar el área y revisar manualmente. No hay publicación, restauración de base activa ni ejecución de instalador. Los campos synthetic_migration_executed=true y production_migration_verified=false distinguen el ensayo del producto. Sigue installation_authorized=false.

Pruebas con base ERP real de laboratorio, empresas, trabajador, expediente privado y PDF cifrado creados por API, y SQL sintético real; se usa intérprete CI en lugar del ficticio de instalación. Se comprueba conservación byte a byte de los archivos originales, rechazo de cambios inesperados y limpieza del intento. No prueba migración de un futuro ERP, sus invariantes nuevas, cambios de columnas permitidos ni autenticidad de código migrador de producción. Para esa fase se requiere política de editor persistente, paquete y código autorizados, entorno de ejecución aislado, plan de diferencias específico de la versión, verificación de la release nueva y retorno seguro. No modificar el candidato congelado.

## Fase 6C2 — planes declarativos de migración firmados (laboratorio)

`update_migration_plan.py` admite un documento separado firmado por la clave Ed25519 de actualización vigente, con dominio propio ERP360-LOCAL-MIGRATION-PLAN-V1 y byte NUL. El sobre exacto contiene payload y signature; el payload tiene format=1, product=ERP360 Local, channel=stable, sequence, manifest_sha256, package_sha256, source_version, target_version, source_schema, target_schema y operations. El plan queda vinculado al manifiesto firmado y al archivo concreto, secuencia, versión y esquema reales; la vigencia deriva del manifiesto. No se admite cambio regresivo de esquema. No se considera autorización comercial de ejecución. La clave es la misma del manifiesto, no una segunda autoridad independiente.

```powershell
python update_migration_plan.py --target C:\ERP360-Lab --preparation-id IDENTIFICADOR_COPIA --plan migration-plan.json --confirm-rehearsal
```

Hasta 32 operaciones, una por tabla y hasta 32 columnas por operación. Cada objeto contiene op, table, columns; cada columna name y type. Se permiten exclusivamente create_table (tabla vacía con id INTEGER PRIMARY KEY) y add_nullable_columns (columnas nuevas inicialmente NULL). Identificadores ASCII minúsculos restringidos, sin prefijo sqlite_; tipos INTEGER, TEXT, BLOB y REAL. Sin SQL libre, scripts, valores por defecto, borrado, DML, modificaciones de registros, cambios de restricciones o ejecución del instalador. No admite columnas generadas/ocultas en tablas ampliadas ni tablas virtuales. No pretende cubrir migraciones destructivas o transformaciones empresariales legítimas: necesitan un protocolo adicional revisado.

Bajo bloqueo y confirmación, revalida preparación, verifica firma y vinculación, comprueba ambas copias con verificadores de release instalada, crea tercera copia temporal exclusiva, ejecuta plantillas SQL fijas en transacción y compara inventario y datos. Para tablas ampliadas compara layout de columnas, DDL esperado reconstruido a partir del esquema de referencia en memoria, proyección tipada de todas las columnas anteriores y NULL en columnas nuevas. Para nuevas tablas exige DDL esperado y ausencia de filas. Objetos restantes y multiconjuntos de filas permanecen intactos. Se comprueba SQLite, FK, integridad empresarial y RRHH con los verificadores de la release anterior. Revalida paquete, fecha, base activa, copias, versión y confianza antes de terminar. Descarta tercera copia. Límite de un millón de filas del laboratorio, sin garantía de rendimiento a gran escala ni conservación de rowid implícitos. Informes agregados sin datos personales. El plan y su resultado no se persisten como autorización; se exige repetir comprobación. Solo datos ficticios hasta aceptación física y controles de acceso.

Pendientes: plan de una versión comercial real, firma Authenticode de producción y política persistente de editor, política de una única autorización de migración por manifiesto/edición (el firmante actual puede emitir planes distintos), validadores de versión destino, pruebas de retorno bajo bloqueo, interfaz e integración. No se ejecutan programas de una actualización ni se sustituye la base activa. production_migration_verified=false, migration_executed=false e installation_authorized=false.

## Fase 7A — punto de retorno y ensayo de recuperación

`update_rollback.py` conserva un punto de retorno independiente bajo backups/update-rollback, sin modificar la base activa ni publicar una release anterior. Requiere instalación detenida, paquete y preparación vigentes, copia preventiva validada y confirmación explícita. Crea rollback-* de manera exclusiva con rollback.sqlite3, previous-active.json (bytes originales del manifiesto activo) y checkpoint.json (recibo local con versión, release, esquema, hashes, secuencia y fecha). Comprueba integridad SQLite/FK, independencia del archivo, validadores empresariales y recuperación RRHH de la release instalada, y revalida el estado anterior antes de publicar el recibo. No copia ni restaura update-trust.json, claves privadas, certificados, configuración ni código de release. Ante fallo ordinario se retira solo el nuevo intento; residuos por corte abrupto requieren revisión.

```powershell
python update_rollback.py create --target C:\ERP360-Lab --preparation-id IDENTIFICADOR_COPIA --confirm
python update_rollback.py rehearse --target C:\ERP360-Lab --checkpoint-id IDENTIFICADOR_RETORNO --confirm
```

El ensayo posterior usa el bloqueo de mantenimiento, verifica los tres archivos y sus hashes, carga los metadatos conservados de la release anterior y exige que esa release siga disponible y sea localmente confiable. No depende de la vigencia del manifiesto de actualización, de que exista la base activa o de que active.json sea utilizable: permite ensayar tras una interrupción de instalación, sin quitar el marcador pendiente. No permite suministrar rutas arbitrarias de código. Usa verificadores de la release anterior y clave externa RRHH cuando procede, no los del paquete recibido. El ensayo se realiza sobre otra copia exclusiva y temporal; elimina sesiones de usuario y portal laboral en transacción, verifica integridad, FK, esquema y multiconjuntos de filas de todas las demás tablas, verifica recuperación empresarial y cifrada y comprueba que el punto de retorno siga intacto. Descarta la copia temporal. No imprime datos personales.

No hay cambio de versión activa, reemplazo de SQLite, eliminación de marcador de instalación pendiente, restauración de confianza antigua ni ejecución del instalador. El resultado rollback_rehearsed=true solo acredita un ensayo; rollback_executed=false. El recibo no es un registro firmado ni inmune a modificación por administradores; conservar ACL, respaldo externo, clave RRHH y release anterior confiable. El manifiesto de release y la copia no constituyen una imagen completa del equipo. No se comprueba la integridad criptográfica de todos los archivos de la release antigua ni se restaura su runtime/configuración. No acredita reinicio funcional, recuperación física ni retorno tras operaciones nuevas: un rollback real debe impedir pérdida silenciosa de transacciones y preservar una copia del estado posterior, proteger el suelo de confianza, resolver la publicación atómica de archivos y coordinar el servicio. No usar con datos reales antes de aceptación. Mantener el candidato original intacto.
