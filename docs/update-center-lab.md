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
