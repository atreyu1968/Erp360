# ERP360 Business Suite Local
## Manual de administración y explotación — candidato de ensayo 0.11.0-beta.2

**Destinatario:** administrador de sistemas y responsable de implantación. **Motor:** SQLite, esquema 112. **Estado:** candidato de ensayo, no certificado para producción. La edición Enterprise y PostgreSQL quedan fuera de alcance.

### 1. Arquitectura y responsabilidades

Una instalación mantiene una sola base empresarial multiempresa en disco local. El proceso de aplicación es el único punto de acceso normal a SQLite; los terminales acceden mediante navegador. El equipo servidor puede actuar también como terminal. No colocar la base activa en SMB, NFS, carpetas de sincronización, almacenamiento extraíble inestable ni compartirla con programas externos. No arrancar dos servidores sobre la misma base.

El administrador del sistema operativo protege el host, archivos, claves, red y copias. El superadministrador de ERP360 gestiona empresas y asignaciones; no adquiere automáticamente acceso a todos sus registros. Cada administrador de empresa gestiona las autorizaciones de su organización. Dar cuentas individuales, permisos mínimos y revisar bajas de personal. No compartir credenciales ni conceder acceso al sistema de archivos a los terminales.

### 2. Selección de la distribución

| Distribución | Requisito | Uso previsto |
|---|---|---|
| Offline x64 | Windows 10/11 x64 | Instalación convencional con entorno privado |
| Online | Windows con Python 3.12, lanzador py, Tkinter y acceso a Internet | Instalación ligera |
| Portable x64 | Windows x64, carpeta local escribible | Evaluación y traslado controlado de carpeta |

Descargar desde una ejecución autorizada de GitHub Actions, comprobar MANIFEST.json, versión, commit y SHA256SUMS.txt. Los artefactos de ensayo no están firmados. Si no puede comprobarse su procedencia, no ejecutarlos; no desactivar la protección de Windows. La comprobación de hash no sustituye una firma de código. No usar datos de clientes reales durante el ensayo.

En PowerShell, desde la carpeta que contiene los archivos extraídos:

```powershell
Get-FileHash .\ERP360-Local-Setup-0.11.0-beta.2-Offline.exe -Algorithm SHA256
```

Comparar los 64 caracteres del hash con la entrada exacta del manifiesto obtenido de una fuente de confianza. Si la versión cambia, sustituir el nombre por el real.

### 3. Instalación, estructura y primer inicio

Ejecutar el EXE correspondiente con el usuario que administrará la instalación. El instalador convencional no requiere elevación y no registra servicios ni abre puertos. Para Portable, extraer todo el ZIP a una carpeta nueva y ejecutar PORTABLE_WINDOWS.bat. No extraer sobre una instalación existente.

| Ubicación | Función |
|---|---|
| %LOCALAPPDATA%\ERP360 Distribution | Distribución, accesos directos y desinstalador |
| %LOCALAPPDATA%\ERP360 | Raíz persistente de instalación convencional |
| data/erp.sqlite3 | Base activa, relativa a la raíz persistente |
| releases/ | Versiones instaladas y entornos de ejecución |
| runtimes/ | Intérpretes privados de instalaciones Offline |
| backups/ | Copias manuales y automáticas |
| logs/ | Registros del servidor autónomo |
| active.json | Manifiesto de la versión activa |
| server-config.json, tls-config.json | Configuraciones de red y TLS, si se han guardado |
| license-trust.pem, license.json | Confianza y licencia de ensayo, si existen |

En Portable la carpeta extraída es la raíz persistente. El directorio data se crea al iniciar. Mantener el árbol completo, no mover únicamente el archivo SQLite.

Abrir Centro de Administración desde Inicio. Mantener Solo este equipo (127.0.0.1), puerto 8000 salvo conflicto. Pulsar Iniciar servidor y después Actualizar estado hasta comprobar respuesta. Abrir ERP360 y configurar administrador con contraseña única de 12–128 caracteres; seleccionar empresa y régimen IVA/IGIC explícitamente, y centro inicial opcional. Crear después los usuarios y permisos necesarios. Revisar ficha fiscal y domicilio. La selección de régimen no certifica que las operaciones o impuestos sean correctos.

### 4. Operación diaria

| Acción | Procedimiento |
|---|---|
| Arrancar | Iniciar servidor; comprobar respuesta; abrir ERP360 |
| Cerrar | Detener servidor propio; esperar fin del proceso y bloqueo libre |
| Diagnosticar | Actualizar estado; comprobar integridad cuando no haya procesos activos |
| Copia manual | Detener todos los procesos; Crear copia manual |
| Servidor autónomo | Detener autónomo; esperar liberación de bloqueo |
| Mantenimiento | Detener servidor y deshabilitar temporalmente inicios automáticos |

El estado de bloqueo ocupado puede significar mantenimiento o un proceso externo; no demuestra que HTTP esté funcionando. No borrar archivos de bloqueo ni usar terminación forzada como procedimiento normal. El cierre de un navegador no detiene el servidor. No apagar el equipo durante una actualización o restauración.

### 5. Implantación en red local

1. Inicializar y proteger la cuenta de administración mediante acceso local.
2. Obtener un certificado PEM y su clave privada para un nombre DNS o dirección IPv4 que coincida con el certificado; proteger la clave con permisos del host.
3. Detener todos los procesos ERP360. Configurar HTTPS en Centro de Administración; para una CA privada, configurar también la CA del diagnóstico y la confianza en los terminales. No aceptar certificados inválidos ni omitir la comprobación de nombre.
4. Guardar Red local y un puerto autorizado. Restringir el firewall del servidor a los terminales o subred autorizados. No publicar el puerto a Internet, no configurar reenvío en el router.
5. Arrancar, comprobar salud HTTPS y acceder desde dos terminales de prueba con cuentas diferentes. Verificar que un usuario no puede consultar otra empresa por URL ni modificar módulos no autorizados.
6. Registrar dirección del servidor, puerto, ubicación de certificados, fecha de expiración y responsable de renovación. No registrar claves ni contraseñas en texto claro.

El instalador por usuario no es un instalador de servicio Windows. El adaptador SCM es experimental: seguir [windows-service.md](windows-service.md) únicamente en un laboratorio. Requiere instalación separada en una ubicación protegida, revisión de ACL, cuenta LocalService y comprobación real del cierre; no conceder permisos generales ni ejecutar como LocalSystem. No combinar tarea de inicio de sesión y servicio. Las tareas de inicio automático no están disponibles en Portable.

### 6. Copias de seguridad y custodia

Configurar Política de copias: intervalo 0 desactiva; de 1 a 168 horas activa la comprobación automática mientras el servidor funciona; conservar entre 2 y 365 copias automáticas. Revisar que aparecen archivos auto-*.sqlite3 y que no hay errores en los registros. La rotación automática no sustituye copias independientes. Acordar un objetivo de pérdida de datos tolerable (RPO) y de recuperación (RTO) con la organización; comprobarlos mediante ensayo, no inferirlos del intervalo.

Para copia manual, detener el servidor y usar el botón del Centro. Se emplea la API de respaldo SQLite y comprobaciones de integridad; no copiar en caliente solo erp.sqlite3 ignorando WAL. Guardar copias en almacenamiento separado, cifrado y con control de acceso; comprobar lectura e integridad periódicamente.

Una copia de base no contiene necesariamente certificados, claves externas de RRHH ni todos los secretos de configuración. Inventariar y respaldar por separado las claves requeridas, incluida ERP_HR_KEY_FILE cuando corresponda, certificados y configuración TLS; guardar los secretos con custodia separada. También conservar la licencia y su clave pública. No incluir claves en capturas, tickets ni correos sin protección. Probar restauración con las claves correctas. Perder una clave externa puede impedir recuperar campos cifrados aunque SQLite sea íntegro.

### 7. Recuperación y restauración

**Recuperación independiente:** seleccionar una copia del mismo esquema, elegir un nuevo archivo .sqlite3 inexistente, y ejecutar Recuperar copia independiente. Se comprueba integridad y, cuando corresponda, material protegido de RRHH. No sustituye la base activa.

**Restauración activa:** detener ERP360, tareas y servicio; comprobar bloqueo libre. Seleccionar una copia validada del mismo esquema, confirmar el reemplazo y conservar la copia preventiva. La operación sustituye los cambios posteriores a la copia, invalida sesiones y requiere revisar permisos y usuarios antes de reabrir el acceso. Si la base activa está corrupta hasta impedir una copia preventiva, este procedimiento puede rechazar la restauración; usar recuperación independiente y asistencia técnica, nunca destruir el original. Mantener una copia de la instalación antes de intentar reparaciones.

Verificar después integridad, acceso del administrador, separación entre empresas, documentos representativos, datos cifrados y balance de prueba. Registrar fecha, origen de copia, resultado, duración y responsable, sin datos personales.

### 8. Actualizaciones y desinstalación

1. Identificar versión activa y esquema. Revisar cambios, compatibilidad y manifiesto del nuevo paquete.
2. Detener procesos e inicios automáticos. Hacer copia independiente y comprobarla.
3. Ejecutar el instalador autorizado sobre la misma raíz persistente (EXE convencional). El motor prepara una nueva versión aislada, realiza copia preventiva y ensaya la migración en una copia antes de activar la revisión.
4. Iniciar y comprobar integridad, acceso, funcionamiento de empresa y flujos críticos. Si falla, detener y conservar registros y copias. No editar active.json manualmente ni forzar una versión anterior sobre un esquema posterior.
5. Reactivar inicio automático solo tras comprobar funcionamiento.

No existe aún un actualizador automático Portable: conservar carpeta completa y emplear un procedimiento de migración validado. La desinstalación convencional retira distribución y accesos directos, pero conserva la raíz persistente, datos, versiones y copias. No es un borrado de datos ni retirada automática de un servicio. La eliminación definitiva requiere autorización, conservación legal aplicable, respaldo y procedimiento separado.

### 9. Licencias y diagnóstico

Consultar [license-activation.md](license-activation.md). En modo de ensayo, detener servidor y fijar una clave pública Ed25519 obtenida del editor, comprobando la huella SHA-256 DER por canal independiente. Importar fichero firmado vigente. No importar nunca una clave privada. No se sustituye la licencia anterior si la nueva no supera la validación. Los estados de licencia y las estadísticas de utilización son informativos, no límites comerciales. No hay revocación, protección comercial definitiva ni control de puestos simultáneos.

### 10. Diagnóstico de incidencias

| Síntoma | Actuación segura |
|---|---|
| No inicia servidor | Revisar estado, registro, puerto, versión activa y permisos. No borrar datos |
| No responde otro terminal | Verificar IP/DNS, HTTPS, certificado, puerto y firewall; no abrir a Internet |
| Instalador falla | Guardar registro de Setup, detener procesos, comprobar espacio y requisitos; no eliminar la raíz persistente |
| Bloqueo ocupado | Identificar proceso o mantenimiento, esperar parada cooperativa |
| Copias ausentes | Comprobar política, ejecución del servidor, espacio, permisos y registros |
| Restauración rechazada | Revisar esquema, origen, bloqueo y claves; conservar original |
| Licencia inválida | Comprobar fichero, clave pública fijada y fechas UTC; contactar al editor |
| Acceso no autorizado | Revisar empresa, rol y permisos; no ampliar permisos globalmente como solución |
| No funcionan datos protegidos RRHH | Revisar disponibilidad de la clave externa, no regenerarla sobre datos existentes |

Al informar de un error indicar versión, distribución, sistema, paso, resultado esperado y observado, y mensajes pertinentes anonimizados. No adjuntar bases reales ni registros con secretos sin autorización y canal seguro.

### 11. Alcance y decisión de puesta en producción

La aceptación de los workflows verifica escenarios definidos, no una certificación de toda la suite. No declarar cumplimiento de VERI*FACTU, Facturae, obligaciones tributarias IVA/IGIC, legislación laboral, cotización, retenciones, nómina, registro horario o protección de datos sin revisión específica y pruebas de producción autorizadas. Los módulos de simulación/laboratorio no equivalen a emisión fiscal, presentación oficial o intercambio efectivo con organismos. Revisar cada proceso con especialistas y responsables de la organización.

Antes de uso real: Windows limpio sin Python global, prueba Offline sin conexión, servicio y ACL, seguridad LAN, respaldo y recuperación, inventario de licencias de dependencias, firma de código, revisión legal y comercial, formación y aceptación del usuario. Registrar todos los resultados en el protocolo de aceptación. Mantener Enterprise fuera de esta implantación.

### 12. Centro de Diagnóstico y Asistencia

Abrir **Centro de Diagnóstico y Asistencia…** y seleccionar **Informe técnico ampliado…** para consultar el diagnóstico local o guardarlo como nuevo archivo JSON. Incluye versión activa, espacio libre, coincidencia de esquema SQLite, estado del bloqueo, política y antigüedad de copias automáticas, modo de red y respuesta local, carga del par PEM y CA, estado experimental de licencia y compatibilidad del entorno Python. No incluye deliberadamente rutas, identificadores de licencia, nombres de equipo, direcciones, credenciales, logs ni registros de negocio. Aun así contiene metadatos técnicos: revisarlo antes de compartir. No se envía automáticamente a nadie y no se sobrescribe un fichero existente.

Para auditar dependencias, detener todos los procesos administrados. Si la instalación está ocupada, el informe marca esa comprobación como no ejecutada. La respuesta local no acredita identidad del servidor; la carga del certificado no verifica por sí sola su vigencia o confianza en terminales. La coincidencia del esquema y la presencia de copias no garantizan integridad, restauración ni seguridad. Usar las operaciones independientes de comprobación de integridad, recuperación y pruebas de aceptación. No se comprueban ACL de Windows ni se exportan logs brutos. El resultado es orientativo, sin certificación comercial. La interfaz y las pruebas de aislamiento del informe están pendientes de validación CI y ensayo visual Windows.

### 13. Histórico de funcionamiento y recuperación ante incidencias

Desde el Centro de Diagnóstico y Asistencia, seleccionar **Histórico del servidor**. La consulta resume los últimos 30 registros con nombre y fecha válidos de arranques autónomos o gestionados por servicio, sin mostrar rutas ni mensajes del log. Distingue salida registrada con código cero, salida con error, registro final sin marcador de salida y registro abierto. Si el bloqueo está libre y existe un registro abierto, lo clasifica como salida no confirmada; si el bloqueo está ocupado o es desconocido, no distingue actividad de interrupción. Un registro abierto no demuestra por sí solo un cierre inesperado, ni la causa de la incidencia. El informe ampliado incorpora únicamente los recuentos de estas categorías. Los arranques manuales desde el Centro de Administración no forman parte de este histórico persistente.

Ante una salida con error o no confirmada: comprobar el estado del servicio y del bloqueo, detener los mecanismos de inicio automático antes del mantenimiento, revisar los registros localmente, comprobar espacio libre, configuración TLS y dependencias y ejecutar la comprobación de integridad con el servidor detenido. Conservar los registros y las copias existentes. Si existe corrupción, evitar sobrescribir la base activa y ensayar la recuperación independiente de una copia verificada antes de decidir una restauración. Si no existen incidencias de integridad, realizar copia preventiva y arranque supervisado; verificar respuesta local y acceso HTTPS desde los terminales. No matar procesos, borrar bloqueos ni restaurar automáticamente. Si no se puede confirmar la seguridad de los datos, escalar la incidencia a soporte. No se configuran reinicios automáticos.

El lanzador autónomo registra también errores de configuración y arranque controlados con código distinto de cero. Se mantienen los últimos 30 registros finalizados según la política existente; no se eliminan registros abiertos automáticamente. Las nuevas pruebas cubren resúmenes acotados, exclusión de datos de logs y consulta después de una parada real del proceso administrado. Pendiente CI y validación de Windows real.

### 14. Asistente de implantación empresarial

Abrir **Asistente de implantación empresarial…** en el Centro de Administración. Sus cinco pasos son preparación de la instalación, administrador y empresa, red y terminales, copias y recuperación y validación. El asistente consulta indicadores booleanos de existencia de administrador de plataforma, empresa y centro activo sin extraer nombres ni credenciales. Son indicadores globales, no validan por sí mismos las pertenencias, permisos, ni que cada empresa tenga centros. Para dar de alta los datos se reutiliza el asistente web y la administración autenticada de ERP360; no se duplican datos ni contraseñas.

La modalidad Desktop guarda escucha en loopback; la modalidad Server del asistente exige instalación convencional, administrador y empresa existentes, certificado y clave TLS cargables y confirmación de revisión del firewall. La comprobación no valida confianza en cada terminal, vigencia de certificados ni ACL. No abre puertos, registra servicios, ni impone límites de licencia. Los cambios requieren bloqueo libre y se aplican al próximo arranque. Portable mantiene sus controles propios; este asistente no habilita Server en Portable. La política de copias se guarda por separado, con confirmación; se propone revisar 24 horas y 14 copias, sin alterar los valores existentes automáticamente. El último paso no certifica aptitud comercial: completar pruebas de restauración, seguridad, permisos, normativa y aceptación real antes de uso comercial. Pendiente CI y comprobación visual en Windows.

## 15. Protección obligatoria del acceso de red

La configuración de red convencional y el asistente de implantación utilizan ahora la misma validación. Para guardar Server se requiere una instalación convencional, administrador de plataforma y empresa existentes, certificado y clave privada PEM cargables y CA cargable si se ha indicado. Para retirar HTTPS se debe guardar primero Desktop (127.0.0.1). El cambio se realiza con el servidor detenido; no modifica automáticamente certificados, firewall ni servicios.

El lanzador deploy.py rechaza cualquier dirección de escucha distinta de loopback sin HTTPS directo, incluso si se proporciona --secure-cookie. También rechaza la escucha de red en Portable y una instalación sin administrador de plataforma y empresa. Estas restricciones se aplican al arranque manual, gestionado y autónomo. Si existe una configuración LAN antigua sin TLS, arrancar en Desktop y configurar HTTPS antes de volver a Server. HTTP solo para pruebas locales; un proxy HTTPS local, si se utiliza, deberá conectar a loopback y protegerse separadamente. No se autoriza exponer el servicio a Internet.

Ejemplo de arranque convencional LAN, con rutas ficticias y certificado válido:

```powershell
python deploy.py start --target "C:\ERP360" --host 0.0.0.0 --port 8443 --ssl-certfile "C:\certs\erp.pem" --ssl-keyfile "C:\certs\erp-key.pem"
```

La carga de PEM no demuestra confianza, vigencia o identidad del servidor desde otro terminal. Mantener revisión de ACL de la clave privada, SAN, cadena de confianza, firewall y pruebas reales de conexión. El cambio no certifica seguridad ni cumplimiento legal. Se incorpora `tests/test_lan_security.py`; pruebas de guardas con lanzamiento y certificados simulados, pendientes de ejecución consolidada.

### Recuperación de una actualización interrumpida

Las actualizaciones publican los archivos de administración mediante sustitución individual de archivos temporales previamente sincronizados. Tras completar las verificaciones aisladas y antes de publicar, se crea installation.pending.json; el nuevo lanzador rechaza el arranque y las operaciones que requieran una versión activa mientras exista este indicador. Si aparece, detener tareas y servicios, conservar toda la raíz persistente y una copia independiente de los datos y claves externas, y repetir la instalación desde una distribución de confianza compatible sobre la misma raíz. No eliminar manualmente el indicador, ni active.json, ni las carpetas releases. Se conservan las versiones que pudieran haber quedado referenciadas; el indicador solo se retira al completar la publicación. La base empresarial no se migra durante esta publicación; se conserva el proceso de migración posterior con copia preventiva y verificación. Si el primer salto desde un lanzador antiguo se interrumpe antes de publicar el nuevo lanzador, el antiguo todavía desconoce el indicador, pero no se han sustituido los restantes archivos de administración. El mecanismo requiere disco local y coordinación de administradores; no garantiza persistencia de metadatos de directorio ante cualquier corte físico o fallo del almacenamiento. Las pruebas unitarias simulan interrupciones de publicación y reintento; queda pendiente la regresión del candidato y una prueba real de apagado controlado de laboratorio, nunca sobre datos empresariales reales.

### 14. Recuperación en un servidor sustituto

1. Aislar el servidor averiado y detener cualquier mecanismo de arranque. Conservar su almacenamiento original, copia SQLite verificada, claves externas bajo custodia, información de configuración, licencia y ancla pública obtenida del editor. No copiar ejecutables de un equipo comprometido.
2. Instalar la distribución de confianza de la misma versión/esquema en una raíz nueva, sin arrancar ni inicializar la aplicación. Mantener el destino en Desktop sin TLS configurado, sin servicio ni tareas programadas y sin exposición de red. Preparar previamente el acceso seguro a la clave externa de RRHH si se necesita; no regenerarla ni incluirla en la base de datos.
3. Con los procesos detenidos, ejecutar desde una consola autorizada (rutas ilustrativas):

```powershell
py -3.12 "C:\ERP360-Nuevo\deploy.py" restore-new --target "C:\ERP360-Nuevo" --source "E:\Respaldo\erp.sqlite3" --confirm-restore
py -3.12 "C:\ERP360-Nuevo\deploy.py" check --target "C:\ERP360-Nuevo"
````

La acción exige confirmación, destino sin base ni ficheros auxiliares, modo local y ausencia de configuración TLS. Comprueba esquema, integridad estructural y recuperación RRHH sobre una copia aislada; invalida sesiones web y del portal laboral; publica sin sobrescribir un destino existente. No copia automáticamente certificados, claves, licencias, rutas de origen ni ejecutables. Si falta la clave de RRHH necesaria o falla la verificación, no publica la base. No se admiten migraciones de esquema con esta acción. En caso de fallo conservar copia y destino, revisar la incidencia antes de repetir. No usar la antigua raíz a la vez que la recuperada.

4. Arrancar únicamente en loopback y verificar acceso administrativo, pertenencias, empresas, documentos, balances, RRHH y fechas de los datos. Importar la licencia vigente con el procedimiento de confianza habitual; confirmar con el editor los derechos de traslado. Reconfigurar política de copias y certificados adecuados al nuevo nombre, firewall, confianza de terminales, servicio Windows y sus ACL. Habilitar LAN únicamente después de aceptación y pruebas de conectividad. Revisar el RPO/RTO observado y registrar el ensayo.

Este procedimiento no es una copia completa de sistema ni un failover automático. No garantiza recuperación si se pierden la base o las claves, ni sustituye las pruebas en un segundo ordenador real. Incluye seis pruebas unitarias y un ensayo de instalación separado en el smoke test de Windows/Linux, pendientes de resultados de CI.

#### Asistente gráfico de recuperación empresarial

En el Centro de Administración de la instalación sustituta, pulsar **Recuperación en otro equipo…**. Seleccionar una copia SQLite; el asistente comprueba que el destino está sin inicializar, que el bloqueo está libre, que no está configurado LAN ni TLS, que el directorio de datos no está redirigido y que el esquema de origen coincide. Muestra versión y tamaño, sin presentar registros de negocio. La previsualización no certifica integridad ni disponibilidad de claves. Revisar la custodia de claves externas y confirmar que se han detenido los servicios y aislado el servidor original. Pulsar Verificar y recuperar y confirmar explícitamente la operación. El motor restore-new repite las comprobaciones bajo bloqueo y verifica la copia de forma independiente antes de publicar; el resultado y los errores se muestran en el registro local. No se inicia el servidor, no se configura LAN ni se importan automáticamente certificados o licencias. Tras éxito, comprobar integridad y seguir los pasos 4 de la recuperación en servidor sustituto. Si el destino contiene una base, usar el circuito separado de restauración activa previa autorización; el asistente nunca sobrescribe una base. Cuatro pruebas de previsualización publicadas, pendientes de CI; falta ensayo visual real en Windows y recuperación entre equipos físicos.
