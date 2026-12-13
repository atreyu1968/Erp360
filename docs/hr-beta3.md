# ERP360 0.8.0-beta.3 — Portal PWA y fichajes QR
Esquema 70. Entorno de ensayo con datos ficticios. No acredita cumplimiento normativo ni presencia física.

## Alta del terminal
RRHH → Terminales QR → Crear terminal. Seleccionar centro y nombre. Copiar la credencial aleatoria mostrada una sola vez. Abrir /terminal en la tablet e introducirla. No se guarda en localStorage ni se incorpora a la URL. El terminal no necesita sesión administrativa y no consulta empleados. Revocar desde RRHH invalida la credencial y los desafíos emitidos. Para reiniciar, introducir la credencial de nuevo. Custodiarla de manera segura.

## Fichaje
El terminal genera un desafío aleatorio de 45 segundos, renovado cerca de su caducidad; solo se guarda su hash. La cámara habitual del teléfono abre el enlace /worker#qr=... en el navegador. El portal retira el fragmento de la barra y conserva el código en memoria, durante la autenticación si es necesaria. Seleccionar la acción de fichaje. Servidor valida identidad, empresa, centro, vigencia, secuencia y no reutilización del mismo código por el mismo trabajador. Varios trabajadores pueden usar un mismo desafío una vez cada uno. Un código no sustituye una credencial personal. El historial efectivo distingue los fichajes QR. El registro original y el vínculo QR son inmutables en la aplicación.

El fichaje directo sigue habilitado. Un QR puede fotografiarse y compartirse durante su vigencia, por lo que no demuestra presencia física ni ubicación. No se usan geolocalización, biometría ni reconocimiento facial. La selección de la política de fichaje por centro está pendiente.

## PWA
Abrir /worker mediante HTTPS (localhost admite pruebas). Manifest, iconos PNG 192/512, modo standalone y service worker de red. En navegadores compatibles usar Instalar aplicación o Añadir a pantalla de inicio. No se almacenan datos personales ni credenciales en caché de aplicación; no hay fichajes offline. La instalación y lectura con cámara real deben comprobarse en Android/iOS y según el navegador. La prueba Chromium automatiza el enlace QR y las pantallas, no la cámara ni el diálogo nativo de instalación.

## Pendiente antes de producción
TLS obligatorio, MFA, recuperación segura de credenciales, políticas de centro, registro y revisión de incidencias, límites de autenticación globales, seguridad de tablets compartidas, revisión de la conservación, auditoría independiente y pruebas reales de dispositivos. No utilizar datos reales.
