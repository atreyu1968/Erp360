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
