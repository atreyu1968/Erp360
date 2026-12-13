# ERP360 0.8.0-beta.5 — Seguridad del portal laboral
Esquema 72. Entorno de ensayo, exclusivamente datos ficticios. No acredita aptitud para producción.

## Segundo factor
Portal → Seguridad → Configurar doble factor. Introducir contraseña actual, registrar manualmente la clave temporal de alta en una aplicación TOTP (SHA1, seis dígitos, 30 segundos) y confirmar con un código. La configuración pendiente caduca en diez minutos. La clave TOTP se almacena cifrada mediante AES-GCM y una subclave HKDF independiente, derivada de la clave maestra de RRHH. Requiere ERP_HR_PRIVATE_LAB=1 y ERP_HR_KEY_FILE válidos. Activar revoca las sesiones y muestra ocho códigos de recuperación aleatorios de un solo uso, almacenados solo por hash. Guardarlos fuera del portal. En accesos posteriores se requiere contraseña y código TOTP o código de recuperación. Se admite una ventana temporal de un paso a cada lado y no se reutiliza un paso ya aceptado.

## Contraseña y sesiones
El trabajador puede cambiar su contraseña con la actual y, si MFA está activo, un segundo factor. El cambio revoca las sesiones. Desactivar MFA también requiere contraseña y segundo factor y revoca sesiones. El responsable RRHH puede revocar sesiones, pero no consultar la clave TOTP ni los códigos de recuperación. Cambiar la contraseña desde la ficha administrativa no desactiva el MFA activo. No hay procedimiento automático de recuperación si se pierden todos los factores. Las cuentas existentes no quedan obligadas a activar MFA.

## Limitación y auditoría
Se conserva bloqueo de cuenta tras cinco fallos y se añade ventana global de 120 intentos de login por minuto y ocho operaciones sensibles por cuenta cada cinco minutos. Son límites locales de ensayo, no protección distribuida; pueden afectar a usuarios legítimos durante un ataque. Se registran las operaciones de alta, activación, desactivación, cambio y revocación sin guardar secretos. Los registros de autenticación no constituyen una auditoría independiente.

## Pendientes antes de producción
MFA administrativo, políticas obligatorias, recuperación verificada por responsables independientes, pruebas integrales del ciclo de MFA y códigos de recuperación, rotación de claves, TLS obligatorio, gestión granular de permisos y limitación distribuida. La regresión incluye vector TOTP público, ventana de limitación y recorrido Chromium de revocación; no presupone que los flujos completos de recuperación y MFA hayan sido verificados. No utilizar datos reales.
