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
