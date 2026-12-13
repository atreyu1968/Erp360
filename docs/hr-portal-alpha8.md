# ERP360 0.8.0-alpha.8 · Portal del trabajador
Esquema 66. Entorno de ensayo, exclusivamente datos ficticios. El portal es una web adaptable a móviles, no una PWA instalable todavía.

## Acceso
Desde RRHH → trabajador → Cuenta del portal, el responsable crea un nombre de usuario único y una contraseña inicial de al menos 12 caracteres. Habilitar la cuenta. El trabajador entra directamente en /worker, sin seleccionar empresa. La identidad está vinculada a un único trabajador y empresa. Cambiar credenciales, deshabilitar cuenta o desactivar trabajador revoca sesiones.

## Funcionalidades
Entrada, salida y pausas con hora UTC de servidor, historial propio, turnos previstos por intervalo, saldo de vacaciones por año y nuevas solicitudes de vacaciones, permisos y ausencias genéricos. La aprobación queda en el ERP administrativo. No se admiten identificadores de terceros ni motivos médicos. Los fichajes usan el mismo motor y secuencia que los de responsables, con origen worker o supervisor. La migración conserva eventos previos de supervisor.

## Seguridad
Contraseñas scrypt, cookie HttpOnly SameSite strict independiente con ámbito /api/worker, token aleatorio almacenado por hash, caducidad de ocho horas y una sesión por cuenta. Cinco fallos de contraseña bloquean la cuenta cinco minutos. No sustituye un limitador global frente a abuso. Las identidades técnicas de auditoría no tienen pertenencia a empresas ni acceso administrativo. Consultas acotadas por identidad de sesión, sin identificador de trabajador aportado por cliente. Los permisos RRHH existentes controlan la configuración administrativa. No almacenar credenciales en Git ni introducir datos reales.

## Pendientes antes de producción
TLS obligatorio, MFA, recuperación segura de contraseña, cambio autónomo de contraseña inicial, límites globales de autenticación, auditoría independiente, gestión de rectificaciones, QR y kiosco, documentación y nóminas, notificaciones, PWA instalable sin caché de datos personales, roles de aprobación segregados, conservación y exportación reglamentaria. No existe funcionamiento fuera de línea ni certificación de cumplimiento.
