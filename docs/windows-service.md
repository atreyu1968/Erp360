# ERP360 Local — servicio Windows (experimental)

## Requisitos y precauciones

Windows 10/11, Python 3.11+ instalado para todos los usuarios, .NET Framework 4.x, instalación en disco local y administrador de Windows. No utilices el perfil privado de un usuario como raíz de un servicio. La instalación, el intérprete y el ejecutable deben estar protegidos contra modificaciones por cuentas no autorizadas. LocalService necesita lectura/ejecución del intérprete y programas y acceso de escritura al directorio de datos, bloqueo, copias, registros y ficheros temporales de la instalación. Revisa las ACL con un administrador; no concedas permisos a Everyone ni cambies la cuenta a LocalSystem. Protege las claves externas, certificados y secretos, y configura su disponibilidad para LocalService por un mecanismo seguro. Esta herramienta no automatiza esos permisos ni los secretos.

Inicializa ERP360 en modo local, configura HTTPS y confianza de los terminales para LAN y detén todos los procesos ERP360. Elimina/deshabilita la tarea de inicio de sesión si ya existe. No combines ambos mecanismos. Guarda una copia verificada. La configuración LAN requiere certificado PEM compatible.

## Procedimiento de laboratorio

En una consola de administrador, usa el Python de instalación para todos los usuarios (ejemplo de raíz C:\ERP360-Server; sustituye por la ruta real). Ejecuta:

```bat
cd /d C:\ERP360-Server
py -3 windows_service.py build --target C:\ERP360-Server --confirm
py -3 windows_service.py register --target C:\ERP360-Server --python "C:\Program Files\Python312\python.exe" --confirm
py -3 windows_service.py status --target C:\ERP360-Server
py -3 windows_service.py start --target C:\ERP360-Server --confirm
```

La ruta Python es ilustrativa. El registro usa LocalService con inicio automático retrasado y nombre derivado de la ruta. Comprueba permisos y estado SCM, los registros en logs y la conexión HTTPS desde un terminal. SCM RUNNING indica que el adaptador ha iniciado el proceso, no demuestra salud de HTTP. Si falla, revisa los registros y el Visor de eventos; no fuerces el cierre de SQLite.

Para detenerlo y retirarlo:

```bat
py -3 windows_service.py stop --target C:\ERP360-Server --confirm
py -3 windows_service.py status --target C:\ERP360-Server
py -3 windows_service.py remove --target C:\ERP360-Server --confirm
```

Espera al estado STOPPED y al desbloqueo antes de modificar o restaurar datos. El servicio pide una parada cooperativa; Windows puede imponer límites durante apagado o reinicio. No elimina datos ni copias. La compilación no sobreescribe un ejecutable existente. La instalación del servicio requiere una revisión y prueba real en Windows; no se distribuye como EXE firmado ni se activa por defecto. 
