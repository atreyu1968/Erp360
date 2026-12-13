# ERP360 Licensing Center — emisión experimental

Herramienta exclusiva del editor de ERP360, no del cliente. Desde la raíz del repositorio, con las dependencias instaladas, ejecutar `python -m licensing_issuer.issuer`. El directorio licensing_issuer no forma parte del conjunto de archivos raíz que empaquetan los instaladores y Portable.

## Custodia

Crear una carpeta privada fuera del repositorio, fuera de la distribución y fuera de carpetas sincronizadas. Aplicar permisos restrictivos (ACL de Windows, modo 0700 de directorio en Unix), cifrado de disco y respaldo cifrado separado. No almacenar frase de protección en argumentos, registros, archivos del proyecto ni historial de consola. No enviar la clave privada al cliente. La generación exige una frase de al menos 16 bytes y utiliza PKCS#8 cifrado. Los archivos nunca se sobrescriben; los permisos 0600 en Unix no equivalen a ACL de Windows. La protección real depende del equipo emisor.

Ejemplo con rutas ilustrativas que deben existir y estar protegidas:

```text
python -m licensing_issuer.issuer generate-key --private "D:\ERP360-Emision\private.pem" --public "D:\ERP360-Emision\public.pem"
python -m licensing_issuer.issuer issue --private "D:\ERP360-Emision\private.pem" --edition professional --not-before 2026-12-13 --expires-on 2027-12-13 --output "D:\ERP360-Emision\licencia-001.json"
python license_verify.py "D:\ERP360-Emision\licencia-001.json" --trusted-key "D:\ERP360-Emision\public.pem"
```

Para licencia sin caducidad usar --perpetual en lugar de --expires-on (no admitido en trial). El verificador devuelve 0 si válida en fecha, 2 si futura/caducada y 1 si inválida. Una licencia no incluye datos personales, límites de puestos ni vínculo a hardware. No existe aún registro de clientes, renovación/revocación comercial, ancla de confianza de producción, rotación de claves, política contra manipulación del reloj, ni integración de activación. No se restringe ERP360. No generar claves de producción en CI ni en este repositorio.

Las pruebas crean pares efímeros y licencias en directorios temporales. Antes de comercializar, revisar licencias de distribución, custodia, recuperación y condiciones contractuales. La firma de licencia no sustituye la firma del instalador.

## Registro comercial independiente

El módulo `licensing_issuer.registry` conserva clientes, licencias firmadas, huellas SHA-256, renovaciones y eventos en una base SQLite exclusiva del emisor. No almacena claves privadas ni contraseñas. No se distribuye con el ERP. Usa un archivo nuevo en un directorio protegido, distinto de la base empresarial.

Ejemplos (rutas ilustrativas):

```text
python -m licensing_issuer.registry --db D:\ERP360-Emision\registro.sqlite3 init
python -m licensing_issuer.registry --db D:\ERP360-Emision\registro.sqlite3 add-customer --name "Cliente de prueba"
python -m licensing_issuer.registry --db D:\ERP360-Emision\registro.sqlite3 customers
python -m licensing_issuer.registry --db D:\ERP360-Emision\registro.sqlite3 issue --customer ID_CLIENTE --private D:\ERP360-Emision\private.pem --edition professional --not-before 2026-12-13 --expires-on 2027-12-13
python -m licensing_issuer.registry --db D:\ERP360-Emision\registro.sqlite3 licenses --customer ID_CLIENTE
python -m licensing_issuer.registry --db D:\ERP360-Emision\registro.sqlite3 export --id ID_LICENCIA --output D:\ERP360-Emision\licencia.json
```

Para renovación, añade --renewed-from ID_LICENCIA_ANTERIOR; se exige el mismo cliente, inicio posterior al vencimiento y una sola renovación directa. La licencia anterior se conserva y no se revoca automáticamente. El documento firmado se guarda de forma transaccional antes de exportar, de modo que un error de escritura no impide recuperar el original. La huella comprueba corrupción accidental, no prueba que una base manipulada sea auténtica; verifica siempre la firma con la clave pública confiable. Protege y respalda el registro; no incluye autenticación multiusuario, cifrado de SQLite, revocación, facturación, panel gráfico ni vinculación de las licencias a instalaciones. Los eventos son historial operativo, no auditoría inmutable. El emisor directo anterior sigue siendo un modo de ensayo sin registro comercial. No utilizar datos reales hasta revisar seguridad y protección de datos.

## Interfaz gráfica experimental

Desde el repositorio del editor, con Python, Tkinter y requirements.txt instalados, ejecutar `python -m licensing_issuer.gui` (opcionalmente `--db RUTA`). Permite crear/abrir registro, crear clientes, generar claves en ficheros separados, emitir, renovar y exportar licencias, consultar vigencia temporal e historial. La frase de protección se pide en un diálogo enmascarado; no se guarda en el registro. Las fechas son UTC. No se fuerza la sobreescritura. Utiliza el mismo controlador de registro probado; no contiene credenciales ni claves reales. Requiere una cuenta local de confianza y un directorio protegido; no hay autenticación interna ni cifrado de la base. No se incluye en las distribuciones cliente. La prueba de renderizado usa Xvfb y registros sintéticos; no cubre todos los diálogos ni sustituye la validación visual en Windows. Pendiente CI.
