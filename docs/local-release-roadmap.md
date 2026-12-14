# ERP360 Business Suite Local — hoja de ruta de lanzamiento

Decisión de producto: 13/12/2026. La edición Local es el objetivo comercial inmediato. Enterprise con PostgreSQL se abordará después de cerrar Local, sin introducir dependencia del segundo motor en la primera publicación.

## Alcance

Aplicación comercial (no educativa), multiempresa, multiusuario y multicentro, con SQLite alojado en disco local del servidor. Un equipo puede ejercer de servidor y terminal; los restantes terminales acceden por HTTP(S) a la aplicación. Nunca compartir el fichero de base de datos como mecanismo de acceso concurrente por SMB/NFS. Mantener separación de empresas y permisos del superadministrador, administración de empresa y empleados.

## Hitos y condiciones de salida

| Hito | Alcance de aceptación |
|---|---|
| Beta 2 | Regresión completa del candidato exacto, rendimiento sintético y límites documentados; sin pérdida de integridad, cruces de empresas o duplicados |
| Beta 3 | Interfaz profesional, navegación consistente, accesibilidad, estados vacíos, errores, resoluciones de escritorio y tablet |
| Beta 4 | Flujos transversales de CRM, ventas, compras, almacén, facturación, contabilidad, tesorería, RRHH, nóminas y control de gestión; verificación de permisos y coherencia documental |
| Beta 5 | Instalación/actualización Local, configuración LAN, arranque/parada, TLS según despliegue, backup consistente y restauración probada, documentación de usuario y administrador |
| RC Local | Ensayo completo de instalación limpia, actualización desde versión anterior, recuperación, pruebas funcionales y fiscales; inventario de limitaciones y resolución de incidencias críticas |
| Local 1.0 | Aprobación explícita de criterios de salida, empaquetado y guía de explotación; no declarar conformidad legal sin revisión de normativa y procesos reales |
| Enterprise | Proyecto posterior: requisitos comerciales, arquitectura PostgreSQL, migración reversible y pruebas independientes |

Las fases Beta existentes son hitos de trabajo del CRM y su integración con la suite, no equivalen a certificación de toda la aplicación. La numeración 1.0 es objetivo propuesto, no versión publicada.

## Requisitos transversales de explotación Local

- El servidor controla todas las escrituras; clientes sin acceso directo al fichero.
- Datos persistentes separados del directorio de instalación; actualización sin sobrescritura y restauración verificable.
- Copias automáticas coherentes con WAL mediante API de backup o mecanismo equivalente, rotación y prueba de recuperación en destino separado.
- Verificación de configuración, usuarios, roles, contraseñas, sesiones y accesos de red; no habilitar acceso público por defecto.
- Medición en equipos y redes representativos, con cargas de lectura y escritura; no fijar una capacidad comercial a partir de ensayos sintéticos.
- Revisión legal/fiscal española y canaria previa a comercialización; distinguir simulación, preparación documental y emisión fiscal real.
- Manuales, instalador y paquete portable cuando sea técnicamente viable; comprobar firmas y requisitos del sistema.

## Fuera de alcance de Local

PostgreSQL, migración de bases de clientes a otro motor, alta disponibilidad distribuida y soporte dual. No abrir una rama Enterprise antes del cierre de Local salvo nueva decisión explícita de producto.

## Preparación de Beta 5: recuperación aislada

El comando de administración instalado admite `recover --target <instalación> --source <copia> --output <nuevo-fichero.sqlite3>`. Requiere detener el servidor administrado, disponer de una copia del mismo esquema que la versión instalada y un destino inexistente. Crea una copia SQLite consistente, ejecuta integridad y verificación de recuperación de RRHH con la clave externa cuando exista material cifrado. Rechaza la base activa como origen o destino, destinos existentes, esquema incompatible y bloqueo de instalación. El fichero de recuperación se elimina si falla la comprobación posterior. No se sustituye automáticamente la base activa ni se restaura una clave perdida. Mantener la clave de RRHH y otros secretos externos en copias separadas protegidas; la verificación de RRHH no equivale a validar todos los certificados o secretos de la instalación. Las pruebas de instalación se amplían para comprobar recuperación, conservación de datos y rechazos en Windows y Linux. Pendiente CI. La auditoría Beta 4 continúa abierta.

## Política de copias automáticas (Beta 5, preparación)

`backup-policy --target <instalación> --interval-hours 24 --keep 14` habilita las copias automáticas en el proceso administrado `start`; por defecto están desactivadas (0 horas). El intervalo admite 1–168 horas y la conservación 2–365 copias. El proceso comprueba cada minuto si corresponde una copia, utiliza la API de SQLite sin detener las escrituras normales, comprueba integridad estructural y publica el fichero solo tras verificarlo. La rotación se limita a nombres automáticos en backups/automatic, después de una copia válida; no afecta a copias manuales ni preactualización. Los comandos backup-policy y backup-due requieren detener el servidor administrado, por el bloqueo existente. Los cambios se aplican al siguiente arranque. No es un servicio de Windows ni una tarea programada del SO; no ejecuta copias cuando el servidor está apagado. El directorio local no sustituye una copia externa protegida ni el respaldo independiente de claves. Pruebas de instalación amplían política, intervalos, rotación y conservación de manuales. Pendiente CI.

## Restauración controlada de la instalación

`restore --target <instalación> --source <copia> --confirm-restore` solo se ejecuta con el servidor administrado detenido y la autorización explícita. Requiere una base activa existente e íntegra y copia del mismo esquema. Verifica una copia temporal independiente en el directorio de datos, elimina sesiones administrativas y de portal en el fichero temporal, comprueba la integridad, exige que SQLite cierre WAL sin ficheros auxiliares y crea una copia preventiva en backups/ antes de sustituir atómicamente el fichero activo. Conserva la copia preventiva para revertir mediante el mismo comando; no migra versiones antiguas ni restaura una clave perdida. Detener también procesos iniciados fuera de deploy.py: el bloqueo solo coordina procesos administrados. Una restauración devuelve usuarios, permisos y contraseñas a la fecha de la copia; revisarlos antes de reabrir el acceso de red. No es un procedimiento de recuperación de base activa corrupta, ni una garantía ante pérdida física de disco. Se amplían las pruebas de instalación con rechazo de confirmación ausente, esquema incompatible, origen activo, bloqueo, restauración y reversión. Pendiente CI.

## Primer Centro de Administración local

Se corrige el fallo de Windows de 49159491041: fsync requiere abrir el fichero temporal en lectura/escritura (r+b), antes de os.replace. La instalación Linux había superado la restauración; Windows falló sin sustituir el original. Se instala admin.py y ADMINISTRAR_WINDOWS.bat junto a deploy.py. La interfaz Tkinter de equipo servidor muestra versión, esquema, existencia de base y bloqueo (no salud HTTP); inicia servidor local en consola separada en Windows, abre el navegador y ejecuta diagnóstico, copia, política, recuperación aislada y restauración previa confirmación. Usa argumentos de subprocess sin shell, conserva los controles de deploy y bloquea cierres de ventana durante mantenimiento. Para parar el servidor se usa Ctrl+C en su consola; todavía no hay servicio Windows, parada gráfica, configuración LAN ni instalador EXE. Se prueba el controlador sin pantalla en Windows/Linux; queda pendiente la prueba visual real de Tkinter y regresión completa. Requiere Python con Tkinter instalado; la instalación es de confianza local, no un panel remoto.

## Control del servidor desde el Centro de Administración

La regresión 49159759418 superó navegador, dependencias e instalación en Windows y Linux; checks aún estaba en ejecución al consultar. Se añade canal stdin privado entre administrador, deploy y servidor Uvicorn para cierre cooperativo del proceso propio, incluido EOF. El proceso supervisor conserva el bloqueo hasta finalizar servidor y trabajador de copias. La interfaz impide cerrar mientras su servidor siga activo; no finaliza procesos externos ni usa PID ajenos. El modo local sigue por defecto; se permite seleccionar HTTP LAN y puerto, guardar bajo bloqueo y abrir el navegador local. La comprobación HTTP de /api/setup es orientativa, no prueba identidad criptográfica. No habilita TLS ni configura firewall o servicio Windows. Se prueba el arranque HTTP real, bloqueo, respuesta, parada y liberación del bloqueo en las instalaciones de Windows/Linux; pendiente CI y prueba visual.

## Ejecución autónoma y registro persistente

El candidato f41f3e7 superó toda su regresión; 5ca9e35 superó instalación Windows/Linux, navegador y dependencias (checks pendiente al consultar). Se instala server_task.py y SERVIDOR_WINDOWS.bat: ejecutan el servidor con server-config.json sin depender de Tkinter, conservando el bloqueo y las copias automáticas. Cada ejecución deja un registro UTF-8 en logs/server-*.log; no hay rotación de registros todavía. La parada autónoma usa stop-unattended o su botón en admin.py; un fichero local con token de ejecución permite cierre cooperativo sin señalar PIDs ni abrir puertos de administración. La carpeta de instalación debe tener ACL restrictivas. Los tokens de ejecuciones anteriores no detienen nuevos procesos; los ficheros de estado se limpian al finalizar normalmente. No se registra automáticamente una tarea de Windows ni se instala un servicio; server_task.py es un punto de entrada en primer plano para su futura integración. LAN sigue HTTP y requiere configuración local inicial. Se amplía la prueba de instalación con arranque autónomo, token erróneo, parada, liberación del bloqueo y registro persistente. Pendiente CI.

## Inicio automático de sesión en Windows y conservación de registros

El candidato 24a178a superó las pruebas de instalación Windows/Linux, navegador y dependencias; checks pendiente al consultar. Se incorpora windows_task.py para registrar voluntariamente una tarea por instalación y usuario en el Programador de tareas, mediante XML, desencadenador de inicio de sesión con demora de 30 segundos, InteractiveToken, LeastPrivilege, IgnoreNew y tiempo de ejecución ilimitado. No almacena contraseña, no eleva privilegios, no es un servicio de arranque previo al inicio de sesión. El administrador puede registrar, consultar o eliminar desde la interfaz, con servidor detenido y confirmación; no se fuerza la sustitución de una tarea existente. El intérprete y directorio deben permanecer en rutas locales accesibles a la cuenta. No se configura reinicio automático tras fallos todavía. Los registros finalizados se conservan hasta los últimos 30; no se borran registros activos .running ni ficheros ajenos. El tamaño individual y los .running de cierres abruptos todavía no tienen rotación. Las pruebas verifican estructura XML y argumentos, política de conservación y aislamiento; no registran tareas reales en CI. Se requiere comprobación manual de alta, inicio de sesión y eliminación en Windows antes de distribuir. Pendiente nueva regresión.

## HTTPS directo para Local

Las pruebas de instalación, navegador y dependencias de 0b0375a fueron satisfactorias; checks pendiente al consultar. Se incorpora TLS directo en start mediante --ssl-certfile y --ssl-keyfile, también en ejecución gestionada y autónoma. Se valida el par PEM antes de iniciar, se activa ERP_SECURE_COOKIE automáticamente y se exige configuración de usuario previa para escucha no local. El Centro guarda rutas externas y nombre DNS/IPv4 en tls-config.json, permite configurar o desactivar HTTPS bajo bloqueo y comprueba la respuesta con validación de CA y nombre, sin saltarse la confianza. La CA opcional solo se usa en el diagnóstico local; debe instalarse por separado en los navegadores/terminales. No se generan certificados de producción, no se gestionan renovaciones, ni se abre firewall. Las claves PEM deben estar protegidas por ACL y no se copian al directorio de datos; el modo actual admite claves sin contraseña interactivamente. La prueba genera un certificado efímero, comprueba HTTPS, rechazo de nombre/CA erróneos, rechazo de HTTP y cookie Secure de alta inicial; pendiente CI. El registro efectivo de la tarea de Windows continúa pendiente de comprobación manual.

## Preparación del servicio nativo Windows

La ejecución 49161091312 superó instalación Windows/Linux, navegador y dependencias; checks pendiente al consultar. Se incorpora adaptador SCM en C# (.NET Framework 4.x) y windows_service.py para compilación y registro explícitos, inicio automático retrasado como LocalService (no LocalSystem), consulta, arranque, parada y eliminación. El servicio ejecuta server_task.py --service-managed con canal stdin y registro persistente; espera el cierre del servidor y las copias sin matar procesos. El modo servicio LAN exige HTTPS. Los permisos del directorio y del intérprete, certificados y claves deben configurarse y revisarse por un administrador antes de registrar; no se modifican ACL ni se instala automáticamente el servicio. Se documenta el procedimiento experimental. Las pruebas ejercitan el proceso servidor y compilación/argumentos en Windows, no registran SCM. Pendiente prueba real de arranque previo al inicio de sesión, parada desde SCM y actualización; no habilitar comercialmente hasta verificar. No incluye recuperación automática tras fallo ni garantías de parada durante apagado forzado.

## Primer instalador gráfico Windows

Se incorpora un asistente Inno Setup 6 en castellano, por usuario sin elevación, con detección de Python 3.12/Tkinter, accesos directos y activación mediante deploy.py. Se mantiene la distribución separada del directorio versionado de datos; la desinstalación de la distribución conserva la instalación, datos y copias. No se registra servicio, no se abre firewall y no se cambia modo LAN. Requiere Python e Internet. El script de compilación empaqueta únicamente código/recursos y genera SHA-256. Se añade workflow Windows de compilación, instalación silenciosa, actualización, desinstalación y comprobación de conservación de datos; publica artefacto sin firma solo tras éxito. Pendiente CI, prueba visual, integración de modalidad Server, dependencias offline y firma. El servicio nativo sigue experimental.

## Instalador autónomo experimental y corrección SCM

El primer instalador ligero pasó el workflow 49161690800 y publicó el artefacto 16695827285. La compilación SCM de 49161431200 falló por referencia ambigua TimeoutException; se especifica System.TimeoutException. Se añade variante Offline x64 con runtime privado CPython 3.12, Tcl/Tk, ruedas locales, instalación pip sin índice y conservación de runtimes usados por versiones activas o previas. CI construye y comprueba las dos ediciones. Pendiente verificar la nueva compilación SCM, el paquete offline, equipo sin Python global, desconexión de red, licencias y firma. El registro efectivo del servicio sigue pendiente.

## Edición portable Windows x64 experimental

El candidato 8336f2c superó instalación Windows/Linux, incluida compilación del adaptador SCM corregido; el instalador Online superó su workflow y Offline seguía en curso al consultar. Se incorpora build-portable.ps1 y un workflow específico: CPython 3.12 x64 privado, dependencias instaladas en su propia biblioteca (no venv con rutas absolutas), manifiesto relativo, lanzador y guía de uso. Se reaprovecha deploy.py para bloqueo, inicio, copias, diagnóstico y recuperación; se ocultan las tareas de inicio de sesión en modo portable. El paquete se genera sin datos y se comprueba con extracción, arranque HTTP, copia, parada, traslado de carpeta y nuevo arranque. Solo se publica ZIP y SHA-256 si el workflow pasa. Pendiente CI, prueba en equipo sin Python, revisión de licencias y firma. No usar la base en SMB/NFS ni sincronización en caliente; disco local recomendado. No se garantiza el traslado de certificados o secretos externos, ni ejecución directa segura desde USB. No hay procedimiento automático de actualización portable todavía.

## Primera configuración guiada y corrección Portable

El workflow 49161983364 publicó los instaladores Online y Offline tras instalar, actualizar y desinstalar conservando datos. Artefactos 16695819761 y 16696276730. El portable 49162265561 falló antes de generar ZIP porque la expresión del esquema no admitía CRLF; se corrige. Se incorpora asistente web de tres pasos para administrador, primera empresa opcional, régimen explícito IVA/IGIC, centro opcional y revisión. El alta se ejecuta en una única transacción de /api/setup, con compatibilidad de alta sin empresa. Se asigna al administrador inicial rol admin de esa empresa; se registran auditorías. La red y copias permanecen en el Centro de Administración del host; el navegador no modifica ficheros locales. Prueba API de rollback total y alta exitosa; navegador comprueba discrepancia de contraseña y alta sin empresa. Pendiente nueva regresión y prueba visual.

## Estabilización del asistente y Portable

La ejecución 49162543510 falló al analizar build-portable.ps1: la sustitución previa había truncado la expresión regular al interpretar el signo dólar en la cadena de reemplazo. Se reconstruye la línea completa y admite finales CRLF/LF. El navegador 49162543502 falló antes de mostrar setupform: select() requiere pares [valor, etiqueta], no HTML; corregido según la firma real. La prueba añade selección IGIC, revisión de empresa y centro y navegación hacia atrás antes de completar la modalidad sin empresa. No se inicia todavía la imposición de licencias: primero se estabilizan el asistente y las distribuciones. Pendiente nueva regresión. El candidato 8336f2c completó regresión general y ambos instaladores.

## Recuperación de Portable y prototipo de licencias

La ejecución 49162743657 falló porque la corrección anterior dejó un bloque PowerShell duplicado tras la llave final. Se recupera build-portable.ps1 del candidato original 77a3615 y se reconstruye únicamente la línea del esquema; se verifica que queda un solo finally. No se publica ZIP hasta superar la prueba de traslado. Se incorpora license_verify.py, verificador experimental Ed25519 con esquema estricto, firma sobre JSON canónico, identificador y edición, fecha de inicio y caducidad inclusivas en UTC (o licencia sin caducidad excepto evaluación). Distingue futura, válida y caducada; rechaza alteraciones, claves ajenas, campos duplicados y formatos incorrectos. Tests con claves efímeras generadas en memoria; ninguna clave privada se distribuye. El operador proporciona una clave pública de confianza: todavía no hay ancla de producción, emisor, activación, límites de puestos, política de reloj ni restricción de funciones. No modifica datos ni bloquea ERP360. Precios, modalidades definitivas y política comercial pendientes. Nueva regresión pendiente.

## Herramienta de emisión experimental

El candidato 8fb336b superó instalación Windows/Linux, navegador y auditoría de dependencias; checks y Portable en curso al consultar. Se incorpora licensing_issuer/issuer.py separado del cliente: creación de claves Ed25519 PKCS#8 cifradas, frase interactiva, emisión con identificador aleatorio, verificación previa a escribir licencia y exclusión de sobrescritura. No se generan claves reales en el repositorio ni se distribuye el emisor (los empaquetadores incluyen solo archivos raíz). Pruebas efímeras de firma, contraseña errónea y conservación de archivos existentes. Sigue sin activación, imposición de límites, registro de clientes ni clave pública de producción. Pendiente CI. No se modifica la base empresarial.

## Registro comercial del emisor

El candidato 8fb336b superó Portable (49162953783, artefacto 16696293669) y ambos instaladores. El commit e0238f2 añadió emisión con claves cifradas; su regresión está en curso. Se añade una base SQLite comercial separada, identificada con application_id y versión, inicialización exclusiva, clientes, licencias firmadas, hash de documento y clave pública, renovación enlazada, eventos y exportación recuperable sin sobreescritura. El emisor y registro permanecen fuera del paquete cliente. No se modifica la base ERP, no se imponen restricciones, no se genera clave de producción. Pruebas de aislamiento, renovación, exportación y rechazo de base incorrecta pendientes de CI. Registro experimental sin interfaz gráfica, cifrado en reposo, revocación ni autenticación multiusuario.

## Interfaz gráfica del emisor

El candidato 8fb336b completó toda la regresión; e0238f2 completó ambos instaladores y Portable. d544f7c sigue en regresión. Se incorpora licensing_issuer/gui.py (Tkinter) separado del cliente: pestañas Clientes, Licencias e Historial, alta, emisión/renovación confirmada, generación de claves cifradas y exportación no destructiva, utilizando las funciones de registro existentes. Se añade prueba temporal de renderizado Xvfb y estados de fecha. Pendiente CI y comprobación visual en Windows; no se activan restricciones ni se generan claves de producción. No hay autenticación multiusuario ni cifrado propio de la base comercial.

## Activación offline experimental en el cliente

El Licensing Center superó la prueba de renderizado 49163624911; la regresión general sigue en curso. Se incorpora license_store.py al instalador y Portable, operado desde el Centro de Administración (subproceso con el intérprete activo, que dispone de cryptography). Fijación explícita de clave Ed25519 de ensayo con huella SHA-256 DER recibida por canal independiente, sin sustitución automática; importación de licencia vigente firmada con esa clave, reemplazo atómico y rechazo de licencia caducada, futura o inválida preservando la anterior. Cambios bajo bloqueo de mantenimiento. Consulta de estados sin restricciones; no se modifica SQLite empresarial. No hay ancla de producción, rotación, vinculación a instalación ni política de caducidad; la confianza local configurable no es protección comercial efectiva. El administrador del sistema debe proteger ficheros. Pruebas de rechazo, preservación, bloqueo y comando instalado pendientes de CI. No generar claves de producción en el repositorio.

## Diagnóstico comercial no vinculante y cierre Local

El candidato f06dab8 superó instalación Linux, dependencias y Licensing Center; Windows/navegador/regresión pendientes al consultar. Se añade licencia-diagnostic al Centro de Administración, agregados SQLite solo lectura, modo de red y advertencias informativas. Sin límites numéricos inventados, sin control de puestos simultáneos ni restricciones. Se prueban membresías de un usuario en dos empresas, centros activos/inactivos y ausencia de base. Prioridad de cierre: consolidar todas las regresiones, publicar candidato Local con paquetes del mismo commit, documentar alcance fiscal/laboral y limitaciones, auditoría de instalación en Windows limpio y permisos del servicio, firma/licencias de redistribución, y acordar condiciones comerciales antes de activar controles. No iniciar Enterprise hasta cerrar Local. Nueva regresión pendiente.

## Gate de candidato Local

Los tres paquetes f06dab8a1097 completaron sus workflows; diagnóstico comercial 2fd8cc5 superó instalación Windows/Linux y auditoría de dependencias, resto en curso al consultar. Se incorpora workflow consolidado reutilizando regresión, instaladores, portable y GUI del emisor; solo agrega los artefactos de la misma ejecución tras éxito, comprueba SHA-256 y genera manifiesto de revisión y esquema. No cambia versión, no fusiona PR 57, no firma ni publica release comercial. Pendiente comprobar el gate y auditoría real; consultar docs/local-candidate.md.

## Identidad de distribución y primeros pasos

El candidato 2fd8cc5 completó regresión, instaladores, Portable y GUI. El gate 49164396054 de 1f12ceef había completado instaladores, Portable, navegador, ambas instalaciones, dependencias y GUI; checks en curso. Se añade generación de ICO multirresolución y bitmaps Inno a partir del logo corporativo existente, sin rediseñarlo. Setup, desinstalador y accesos directos usan el ICO. Guía HTML autónoma en castellano con logo incrustado y versión real, incluida en ambos EXE y Portable. Se amplía el trigger del gate para cambios de instaladores. Pendiente compilación de recursos y prueba visual Windows; el generador usa Pillow solo en compilación, no añade dependencia al ERP cliente. No se altera SQLite ni la versión. No se fusiona todavía la PR.

## Manual de administración y protocolo de aceptación

El gate 49164396054 de 1f12ceef completó todos los trabajos y publicó artefacto consolidado 16696429954 (sin firma). El gate de dda8942e1d4c había superado Portable, Online, navegador, instalaciones Windows/Linux, dependencias y GUI; Offline y checks pendientes al consultar. Se añade manual de administración y protocolo de aceptación con criterios verificables, sin declarar resultados manuales ni conformidad fiscal/laboral. No se modifica la aplicación ni la versión. La PR 57 sigue abierta hasta validar la revisión actual y no se inicia Enterprise.

## Integración validada en main

PR 57 pasó de borrador a lista y se fusionó con método merge, comprobando el SHA esperado c777fc542c96ab6bcb59a80c095428148518b7c8, tras el gate 49174858242 (10 trabajos satisfactorios; artefacto consolidado 16701273878). Commit de integración 19ea826f08cc3f5fc5ba72d0fd55b803239ae572, misma raíz de árbol 91af260bcb9eceef33fe0bba320d82cf9e963b35. Se integra como candidato de ensayo, no Local 1.0 ni RC comercial certificado. Se prepara el manual de usuario en rama documental separada; no se altera versión ni esquema. Quedan aceptación manual, redistribución, firma y revisión fiscal/laboral.
