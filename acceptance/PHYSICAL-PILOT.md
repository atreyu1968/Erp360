# Piloto físico Local — Lab 5 congelado

Estado: no ejecutado físicamente. Solo datos ficticios, equipos de ensayo y red aislada. No desactivar SmartScreen/antivirus ni instalar una distribución sin firma en producción. Si las políticas impiden ejecutar, registrar bloqueo; no eludirlas. Windows 10 requiere comprobar edición, soporte y actualizaciones aplicables antes de admitirlo comercialmente.

## Identidad y preparación
- Fuente 03f2aa893759026753eca6dae8c528bdf7ecd38e, schema 112, build 49657272975.
- Offline: https://github.com/atreyu1968/Erp360/actions/runs/49657272975/artifacts/16935635345 ; ZIP exterior SHA256 9b327978c06af223ab116a4f9cef418b16f433dd5d23efad63a4a6eb8aa0604f, EXE 48559898 bytes SHA256 9c453570d957df46c583de4a3595fb10521967cdd2eb56a8a673323f72c4d064.
- Portable: https://github.com/atreyu1968/Erp360/actions/runs/49657272975/artifacts/16933159521 ; ZIP exterior SHA256 40570d66970828320e0837e93c1e58cccf46db283e155d60509257d30ea82a20, ZIP interior 66697484 bytes SHA256 5e555a5b1686e6618f2e946395afba842c4cb2a2ae977e8efd943b0b8c426384.
- Lock SHA256 0202813a02e5e2461da6c52ddfde0cb7d5550bea9c2eb94d348ae160b112cf1d. Online excluido; no trasladar evidencia de Lab 3 ni de Beta 2.
- En PowerShell: Get-FileHash -Algorithm SHA256 -LiteralPath 'ruta del fichero'; comparar sin modificar los originales. Retener una copia exacta segura antes de expiración de artefactos.

## Ejecución
1. Windows 10/11 x64 limpios y representativos, sin Python global, desconectar Internet antes de instalar. Registrar edición/build, parches, aislamiento y resultado. No registrar nombres ni datos personales.
2. Offline: instalar, inicializar empresas ficticias IVA e IGIC, reinstalar, verificar lock y datos, actualizar desde beta.2 exacta; probar rechazo de entradas alteradas solo en copia desechable y restaurar archivos originales. Portable: SSD local, traslado y nuevo arranque. Administrador/instalador al 100/125/150 %, teclado.
3. LAN HTTPS: servidor en SSD local y dos terminales físicos, confianza de CA/nombre, rechazo de certificado incorrecto, permisos y sesiones. Nunca compartir SQLite por SMB/NFS ni exponer a Internet.
4. SCM LocalService y ACL, arranque sin sesión, parada/reinicio; no combinar con tarea programada. Copias automáticas, restauración en destino separado, clave ficticia RRHH, recuperación controlada. No ejecutar corte eléctrico en equipos con datos reales.
5. Circuitos funcionales y rendimiento de acuerdo con docs/local-acceptance-protocol.md. Registrar latencias, fallos, recuperación y condiciones; no confundir CI con prueba física.
6. Copiar physical-pilot-template.json. Rellenar cada fila solo tras verificar criterio; estados pass/fail/not_run. Adjuntar identificadores de evidencia anonimizados, no claves, bases ni URLs privadas. No eliminar filas ni sustituir identidad. SUP/LEG/GATE requieren revisión competente. La firma y la decisión comercial son puertas independientes; si se firma o cambia un binario se debe identificar el nuevo artefacto y reconciliar sus evidencias, no afirmar que el hash unsigned sigue siendo válido.
7. Validar formato en equipo de revisión: python acceptance/check_pilot_evidence.py informe.json ; --require-complete exige todos los casos aprobados. Completitud no autentica evidencias ni autoriza RC1.

Plantilla: 33 controles, todos not_run. No se ha realizado el piloto. La ejecución queda condicionada a autorización de uso de equipos de prueba y política de seguridad.
