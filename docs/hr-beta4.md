# ERP360 0.8.0-beta.4 — Gestión documental laboral cifrada
Esquema 71. Entorno de ensayo, exclusivamente datos ficticios. No es un sistema certificado de gestión documental.

## Configuración
La custodia utiliza el laboratorio confidencial existente: ERP_HR_PRIVATE_LAB=1 y ERP_HR_KEY_FILE con ruta absoluta externa al repositorio, 32 bytes, permisos restrictivos. Para una instalación nueva sin clave: python hr_private.py init-key --path /ruta/externa/hr.key. No sobrescribir una clave existente. En Windows restringir ACL al usuario de servicio. Guardar copia de recuperación de la clave separada de la base de datos. No publicar la clave en Git. La clave documental se deriva de la clave maestra mediante HKDF-SHA256 con contexto específico; AES-256-GCM y AAD de empresa, trabajador, documento y versión protegen contenido. La comprobación de clave existente impide utilizar otra clave. Los metadatos mínimos (identificadores, categoría, autores y fechas) no están cifrados.

## Uso administrativo
RRHH → Ver trabajador → Documentación laboral. Se requiere permiso RRHH y RRHH privado; escritura para subir o publicar. Categorías: contrato, anexo, comunicación, justificante de permiso, certificado, prevención y otro. Solo PDF de hasta 5 MiB; comprobación de tipo, cabecera y final, no análisis estructural ni antimalware. No introducir documentos médicos ni reales.
Añadir PDF, consultar versiones, descargar, añadir una versión posterior con revisión optimista. Todas las versiones son inmutables en la aplicación. La publicación selecciona explícitamente una versión; otra versión no se publica automáticamente. Retirar publicación impide futuras descargas del portal, no borra copias ya descargadas. El historial de publicación conserva autor y fecha.

## Portal
Documentos muestra exclusivamente la versión actualmente publicada de cada documento del trabajador autenticado. La descarga revalida identidad, publicación y versión. No existen enlaces públicos ni previsualización embebida. Las descargas de RRHH y trabajador se auditan; la respuesta se entrega como adjunto y sin caché. Los nombres originales de archivos no se almacenan.

## Recuperación
Con la clave correcta y una copia consistente de la base, ejecutar python hr_documents.py verify --path /ruta/absoluta/copia.sqlite3. Verifica autenticación criptográfica de todas las versiones sin extraer archivos y muestra solo la cantidad. El informe de integridad general comprueba secuencias y marcador de clave; no descifra contenido. Si se pierde la clave, no se puede recuperar el PDF.

## Pendientes antes de producción
Antimalware y saneamiento PDF, límites acumulados y carga concurrente, auditoría independiente, permisos documentales más granulares, rotación y recuperación ensayada de claves, política de conservación y borrado legal, retención y derechos, firma electrónica, evidencias de entrega/lectura, nóminas y documentos oficiales. AES-GCM no protege contra un administrador del servidor con acceso a la clave ni contra archivos maliciosos. No utilizar datos reales.
