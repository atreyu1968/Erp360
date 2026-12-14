# ERP360 Local — servicio Windows (experimental)

## Requisitos y precauciones

Windows 10/11, Python 3.11+ instalado para todos los usuarios, .NET Framework 4.x, instalación en disco local y administrador de Windows. No utilices el perfil privado de un usuario como raíz de un servicio. La instalación, el intérprete y el ejecutable deben estar protegidos contra modificaciones por cuentas no autorizadas. LocalService necesita lectura/ejecución del intérprete y programas y acceso de escritura al directorio de datos, bloqueo, copias, registros y ficheros temporales de la instalación. Revisa las ACL con un administrador; no concedas permisos a Everyone ni cambies la cuenta a LocalSystem. Protege las claves externas, certificados y secretos, y configura su disponibilidad para LocalService por un mecanismo seguro. Esta herramienta no automatiza esos permisos ni los secretos.

Inicializa ERP360 en modo local, configura HTTPS y confianza de los terminales para LAN y detén todos los procesos ERP360. Elimina/deshabilita la tarea de inicio de sesión si ya existe. No combines ambos mecanismos. Guarda una copia verificada. La configuración LAN requiere certificado PEM compatible.

## Procedimiento de laboratorio

En una consola de administrador, usa el Python de instalación para todos los usuarios (ejemplo de raíz C:\ERP360-Server; sustituye por la ruta real). Ejecuta:

```bat
cd /d C:\ERP360-Server
py -3 windows_service.py build --target C:\ERP360-Server --confirm
py -3 windows_service.py register --target C:\ERP360-Server --python "C:\Program Files\Python312\python.exe" --ack-task-review --confirm
py -3 windows_service.py status --target C:\ERP360-Server
py -3 windows_service.py start --target C:\ERP360-Server --ack-task-review --confirm
```

La ruta Python es ilustrativa. El registro usa LocalService con inicio automático retrasado y nombre derivado de la ruta. Comprueba permisos y estado SCM, los registros en logs y la conexión HTTPS desde un terminal. SCM RUNNING indica que el adaptador ha iniciado el proceso, no demuestra salud de HTTP. Si falla, revisa los registros y el Visor de eventos; no fuerces el cierre de SQLite.

Para detenerlo y retirarlo:

```bat
py -3 windows_service.py stop --target C:\ERP360-Server --confirm
py -3 windows_service.py status --target C:\ERP360-Server
py -3 windows_service.py remove --target C:\ERP360-Server --confirm
```

Espera al estado STOPPED y al desbloqueo antes de modificar o restaurar datos. El servicio pide una parada cooperativa; Windows puede imponer límites durante apagado o reinicio. No elimina datos ni copias. La compilación no sobreescribe un ejecutable existente. La instalación del servicio requiere una revisión y prueba real en Windows; no se distribuye como EXE firmado ni se activa por defecto. 

## Diagnóstico gráfico y comprobación de configuración

En el Centro de Administración, abrir Centro de Diagnóstico y Asistencia y pulsar Diagnóstico del servicio Windows. Disponible en instalaciones convencionales de Windows; Portable no registra servicios. Alternativamente, ejecutar `py -3 windows_service.py diagnose --target C:\\ERP360-Server` con la raíz real. No requiere confirmación porque no modifica SCM, registro de configuración, permisos ni datos empresariales. Consulta el estado SCM mediante API nativa, cuenta LocalService, inicio automático retrasado, argumentos del ejecutable, presencia del adaptador e intérprete y existencia consultable de la tarea de inicio de sesión. El informe no muestra nombres de cuenta, rutas ni argumentos originales. Si la consulta de tarea falla, su presencia es desconocida, no se afirma que esté ausente. Si consta una tarea, revisarla y deshabilitarla antes de usar SCM. configuration_matches se refiere únicamente a la configuración del servicio y presencia de archivos, no acredita ausencia de tareas, ACL efectivas, identidad del binario, salud HTTP ni autorización comercial.

Las pruebas unitarias comprueban cuenta, inicio, comando y ausencia de intérprete; las pruebas Windows consultan un nombre de servicio no registrado y analizan argumentos de registro sin crear un servicio. Falta validar en Windows real el registro, arranque previo al inicio de sesión, acceso efectivo de LocalService a rutas y secretos, parada, recuperación y actualización. No automatizar permisos amplios ni reinicios forzados. Estado experimental; pendiente nueva CI.

## Control del ciclo de vida y prevención de doble arranque

Registrar e iniciar requieren revisar el Programador de tareas y declarar dicha revisión mediante `--ack-task-review`. El indicador no sustituye la revisión: una tarea detectada impide la operación incluso con ese indicador; un fallo de consulta no demuestra ausencia. El registro de una tarea de inicio de sesión también se rechaza si existe un servicio de esta instalación. No se elimina ninguna tarea automáticamente. La comprobación de configuración SCM, el bloqueo y HTTPS para LAN preceden al arranque; el estado RUNNING sigue sin acreditar respuesta HTTP ni permisos efectivos.

La parada espera STOPPED hasta 480 segundos y comprueba después que el bloqueo de la instalación se libera (hasta 30 segundos). Si el plazo se agota, se informa del fallo y no se mata el proceso ni se autoriza mantenimiento. La retirada exige servicio detenido, comando coincidente y bloqueo libre; no borra datos ni copias. SCM puede mantener la retirada pendiente mientras existan manejadores abiertos. Verificar de nuevo el estado antes de modificar la instalación, mantener deshabilitados otros mecanismos de inicio y coordinar las operaciones entre administradores: la comprobación puntual no elimina todas las carreras posibles. No se configura reinicio automático ante fallos; una recuperación debe comenzar con la revisión de registros, integridad, permisos y configuración.

Pruebas unitarias añadidas para transiciones, plazos agotados, arranque incompatible, conflictos con tareas y retirada insegura. Pendiente CI y validación efectiva bajo LocalService en Windows real. No se modifica la base de datos ni se automatizan ACL o cambios de seguridad.

## Identidad de la instancia antes de la parada y retirada

La parada controlada exige que ImagePath del servicio registrado identifique la instancia ERP360 esperada: ejecutable absoluto, nombre derivado de la raíz, raíz absoluta e intérprete absoluto, exactamente cuatro argumentos. La retirada repite esta comprobación dentro del bloqueo de mantenimiento tras confirmar STOPPED. No depende de la consulta al Programador de tareas: una incidencia en ese subsistema no impide comprobar la identidad de la instancia. Una configuración de cuenta o inicio incorrecta no impide por sí sola detener el servicio identificado; las rutas relativas o comandos discrepantes requieren revisión manual. Si SCM ya está en STOP_PENDING no se repite la solicitud de parada; se espera STOPPED y liberación del bloqueo. La coincidencia del comando no verifica autenticidad del ejecutable ni elimina carreras con cambios de configuración por otro administrador. Pruebas unitarias publicadas; pendiente ejecución del candidato y validación en SCM real.
