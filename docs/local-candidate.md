# ERP360 Local — procedimiento de candidato de distribución

Local candidate bundle invoca los cuatro workflows de regresión, instaladores, Portable y Licensing Center en la misma ejecución y revisión Git. El trabajo final solo se ejecuta tras éxito de los cuatro, descarga los tres artefactos de esa ejecución, comprueba los nombres, versión y sumas SHA-256, y genera MANIFEST.json, SHA256SUMS.txt y tres binarios. La revisión de origen es el HEAD real de checkout (en una PR, el commit de integración de prueba), no solo el nombre de rama ni la versión de aplicación. Resultado de ensayo, no release comercial ni firma de código. Conserva los cuatro flujos individuales como reutilizables, manuales y por push a main. En PR, solo el gate consolidado inicia la validación para cualquier revisión, también si el cambio no afecta a instaladores. Cancela ejecuciones consolidadas anteriores de la misma PR cuando llega otra revisión; no cancela retrospectivamente los flujos individuales ya en cola. El lanzamiento manual estará disponible cuando corresponda según GitHub Actions.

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

## Comprobación independiente antes de instalar

Descargar el paquete consolidado de una ejecución aprobada. Obtener del checkout de esa ejecución el SHA completo de 40 caracteres (no necesariamente el HEAD de la rama). Desde una copia de confianza del código de verificación, con Python 3.11 o posterior, ejecutar:

```powershell
python installer/release_bundle.py --verify C:\\ERP360-Candidate --source-sha SHA_COMPLETO_DE_LA_EJECUCION
```

Sustituir el marcador por el SHA real; extraer primero el ZIP de artefactos en una carpeta nueva. El verificador no ejecuta los EXE, no extrae el Portable ni modifica datos. Contrasta los tres nombres, tamaños, sumas SHA-256, esquema de manifiesto, revisión y ausencia de archivos adicionales. Un fallo obliga a rechazar el conjunto. El gate utiliza también esta validación tras ensamblar los paquetes. No se debe ejecutar un verificador obtenido del propio paquete sin verificar su procedencia. Una coincidencia de hashes y revisión no prueba autenticidad frente a la sustitución coordinada de todos los archivos: seguir exigiendo procedencia de confianza y firma de código para comercialización. Las pruebas de regresión incluyen corrupción, discrepancias de revisión, duplicados JSON, rutas no admitidas y contenido extra. Pendiente comprobar la ejecución CI de esta revisión.

## Inventario de componentes de distribución

Cada paquete incorpora COMPONENTS.json, generado en compilación por installer/component_inventory.py. En el instalador convencional se conserva en %LOCALAPPDATA%\\ERP360 Distribution; en Portable se encuentra en la raíz extraída. El inventario Online recoge requisitos directos fijados; no representa las dependencias transitivas que se resolverán en el equipo destino. Offline y Portable añaden identidad, versión, SHA-256 de ruedas de entrada, declaración de licencia y rutas de avisos encontradas en sus METADATA y dist-info, así como versión de CPython y SHA-256 de LICENSE.txt del runtime. El compilador rechaza dependencias directas no fijadas, ruedas duplicadas, falta de requisitos directos o ausencia de licencia del runtime. Las pruebas CI comprueban que el inventario llega al paquete instalado o extraído. No se declaran derechos de redistribución por el mero hecho de encontrar un identificador de licencia.

### Pendientes de revisión antes de distribución comercial

- Contrastar cada componente y versión con sus términos originales, incluidas dependencias nativas de las ruedas, CPython, Tcl/Tk, SQLite, OpenSSL, pip/ensurepip y runtime de Microsoft.
- Revisar Inno Setup, fuentes y recursos gráficos, incluidas las condiciones de uso comercial y avisos que deban entregarse.
- Verificar las licencias y avisos efectivos dentro de cada distribución final, no solo en las ruedas originales; conservar copias de los textos requeridos y documentar las obligaciones de código fuente cuando sean aplicables.
- Inventariar el entorno realmente instalado en modalidad Online, cuya resolución transitiva no es fija, y revisar las licencias correspondientes.
- Completar un SBOM de la distribución final y firmar los ejecutables cuando exista certificado autorizado. COMPONENTS.json es un inventario preliminar de evidencia, no un SBOM completo, ni aprobación jurídica ni firma digital.

Estado: implementación y pruebas publicadas; pendiente confirmar las ejecuciones CI de esta revisión y completar la revisión de redistribución. No cambiar esquema SQLite ni política comercial en esta fase.

## Auditoría del entorno instalado

La activación de una nueva versión instalada ejecuta runtime_inventory.py con el intérprete aislado de esa versión, contrasta todos los requisitos directos fijados y ejecuta pip check. Si hay discrepancias o incompatibilidades, se rechaza la activación antes de la copia preventiva y de la migración de ensayo. El informe INSTALLED-COMPONENTS.json queda en la carpeta versionada releases/<versión>; Portable lo genera antes de empaquetar. Incluye paquetes realmente instalados, versiones, avisos declarados, presencia de archivos de aviso registrados, versiones de Python, SQLite y OpenSSL. No incluye datos de la empresa ni abre SQLite empresarial.

Para repetir la comprobación, detener el servidor administrado y utilizar el intérprete de la instalación (en Online se puede usar py -3.12 como lanzador), seguido de deploy.py runtime-audit --target <raíz de instalación>. El comando obtiene el intérprete de la versión activa, imprime JSON en consola y devuelve código distinto de cero si falla; no modifica el informe original ni activa otra versión. En Portable ejecutar desde su intérprete privado. La función requiere una versión que incluya runtime_inventory.py. Las pruebas verifican discrepancias, paquetes ausentes, avisos y diagnóstico antes y después del traslado Portable. No supone comprobación exhaustiva de archivos contra RECORD, SBOM completo, revisión legal ni autorización de redistribución. Pendiente CI.

## Centro de Diagnóstico y Asistencia

Desde el Centro de Administración del host, abrir Centro de Diagnóstico y Asistencia. El resumen muestra versión y esquema, modo Portable/instalado, estado del bloqueo, respuesta del endpoint configurado, existencia de la base, modo LAN/local, puerto, HTTPS y presencia de archivos TLS, política y número de copias locales, espacio libre y presencia de inventario y licencia. El resumen no abre la base empresarial, no consulta claves ni recopila registros. No confundir existencia de archivos con integridad o validez, ni respuesta HTTP con identidad del proceso. Permite actualizar el resumen y exportarlo como JSON nuevo, con confirmación y sin sobrescribir otro archivo. Revisar la información técnica (puerto y estado de red incluidos) antes de compartirla; no se envía automáticamente. El panel enlaza la auditoría de dependencias, la comprobación de integridad y la consulta de licencia a los comandos existentes, con sus bloqueos y registro local. Para comprobaciones profundas detener el servidor. No es una consola remota, no ejecuta reparaciones automáticas y no incluye registros brutos ni datos de negocio en el informe exportado.

Las pruebas de instalación comprueban el resumen, exclusión de la ruta de instalación, exportación no destructiva, estado durante bloqueo y ejecución del diagnóstico del runtime. Queda pendiente comprobar CI y renderizado real en Windows, escalas de pantalla y navegación por teclado. No cambia el esquema ni las restricciones comerciales.

## Control de ejecuciones y bloqueo de salida

La auditoría funcional FUN-01 a FUN-06, SEC-01, PERF-01 y REC-01 está incorporada al código y a docs/local-acceptance-protocol.md. La publicación de los ensayos no acredita su ejecución. Al revisar el commit 4b1b1382195e045f984d0a0551353a06d99c44ce, los cinco workflows estaban en cola. Se elimina el disparo PR redundante de los cuatro workflows reutilizables para nuevas revisiones y se conserva la validación consolidada completa. Revisar los nombres de checks exigidos por la protección de rama antes de fusionar: no se cambian automáticamente las reglas de protección. No se cancela manualmente el histórico ni se cambia la rama principal.

La salida del candidato queda bloqueada si falla cualquiera de los cuatro controles llamados. No sustituir pruebas pendientes por informes de versiones anteriores. Tras superar el gate de la revisión exacta, completar las verificaciones manuales y jurídicas, inventario de distribución y firma; solo entonces evaluar una RC. La versión interna sigue siendo 0.11.0-beta.2, esquema 112. El artefacto seguirá identificado como candidato de ensayo sin firma y commercial_ready=false. No se publica una release comercial desde el workflow.
