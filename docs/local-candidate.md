# ERP360 Local — procedimiento de candidato de distribución

Local candidate bundle invoca los cuatro workflows de regresión, instaladores, Portable y Licensing Center en la misma ejecución y revisión Git. El trabajo final solo se ejecuta tras éxito de los cuatro, descarga los tres artefactos de esa ejecución, comprueba los nombres, versión y sumas SHA-256, y genera MANIFEST.json, SHA256SUMS.txt y tres binarios. La revisión de origen es el HEAD real de checkout (en una PR, el commit de integración de prueba), no solo el nombre de rama ni la versión de aplicación. Resultado de ensayo, no release comercial ni firma de código. Conserva flujos individuales. Se ejecuta al modificar el gate en PR y podrá lanzarse manualmente cuando el workflow esté disponible en la rama predeterminada.

## Estado de partida

Los paquetes de f06dab8a1097 superaron instalación/actualización/desinstalación y traslado portable; los artefactos 16697406076 (online), 16697571293 (offline) y 16697231551 (portable) están disponibles como ensayo. La numeración interna sigue siendo 0.11.0-beta.2. La PR 57 sigue abierta; no se fusiona mientras la regresión esté pendiente.

## Criterios para el cierre

- Regresión del candidato exacto, sin fallos de instalación ni flujos empresariales críticos.
- Windows 10/11 limpio, sin Python global, prueba Offline desconectada y revisión visual; ensayo LAN HTTPS con varios terminales reales.
- Registro y parada real del servicio Windows con cuenta y ACL revisadas; respaldo, recuperación y actualización.
- Inventario de dependencias y licencias de redistribución, revisión de seguridad, firma digital y publicación controlada.
- Guía de explotación, tratamiento de datos, limitaciones de módulos fiscales/laborales y revisión jurídica antes de uso real.
- Acuerdo sobre condiciones comerciales, ancla de producción y política de caducidad; actualmente las licencias son informativas.
- Aprobación de salida a RC y posterior Local 1.0; Enterprise queda fuera de esta fase.

SHA-256 detecta corrupción frente al manifiesto de confianza, no acredita por sí sola el origen frente a una modificación maliciosa. No introducir datos empresariales reales en paquetes de ensayo.
