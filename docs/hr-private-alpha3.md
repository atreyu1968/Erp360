# ERP360 0.8.0-alpha.3 · Expediente confidencial (laboratorio)

Esquema 61. Solo datos ficticios. No es autorización de uso real ni certificación de cumplimiento.

## Activación local
1. Crear una carpeta privada fuera del repositorio y las copias de base de datos. En Windows, restringir sus ACL a la identidad del servicio y al operador autorizado.
2. Ejecutar `python hr_private.py init-key --path /ruta/privada/hr.key` con una ruta absoluta propia. No reutilizar la clave de certificados ni subirla a Git.
3. Definir ERP_HR_KEY_FILE con la ruta absoluta y ERP_HR_PRIVATE_LAB=1 en el entorno del servidor. Sin ambas condiciones el contenido no se puede leer ni escribir.
4. Custodiar una copia de recuperación de la clave por separado, con acceso restringido. No perderla: no existe recuperación por contraseña ni rotación implementada.
5. Recursos humanos → trabajador → Expediente confidencial. Solo datos ficticios.

## Controles
AES-256-GCM, nonce aleatorio de 96 bits y datos autenticados que vinculan empresa, trabajador y revisión. La base guarda ciphertext y metadatos, no los campos privados en claro. La primera escritura vincula la clave a la base; una clave equivocada bloquea incluso nuevas fichas. No se registra el contenido en auditoría. Consultas de contenido y cambios satisfactorios se auditan. La API exige pertenencia a empresa y permisos RRHH y Expedientes confidenciales. Los administradores de empresa tienen todos los permisos según el modelo vigente; los demás no reciben el permiso privado por defecto. El superadministrador de plataforma sin pertenencia no accede. No hay restricción adicional por centro aún.

La revisión evita sobrescrituras concurrentes. El formulario se elimina del DOM al cerrar, guardar o cambiar de empresa; la respuesta se marca no-store. Estas medidas no garantizan borrado de la memoria del navegador ni evitan capturas, extensiones, malware o acceso de operadores del servidor.

## Verificación de recuperación
Con la clave original configurada, ejecutar `python hr_private.py verify --path /ruta/absoluta/copia.sqlite3`. Consulta de solo lectura: verifica autenticidad de todos los expedientes e informa del número, sin imprimir los valores. En caso de fallo devuelve error. El informe de integridad general solo verifica estructura y referencias, no sustituye esta comprobación criptográfica. Probar restauraciones en un entorno aislado.

## Pendientes antes de producción
TLS obligatorio, MFA/reautenticación, rotación y custodia de claves, política de conservación y supresión, verificación de ACL Windows, registros de accesos fallidos y protección de auditoría, validación de DNI/NIE/NUSS/IBAN, documentos adjuntos con controles de tipo y tamaño, derechos de acceso y rectificación, evaluación de riesgos y revisión de seguridad independiente. No introducir datos reales en texto libre ni en el laboratorio.
