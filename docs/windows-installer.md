# Instalador gráfico de ERP360 Local (primera versión)

El asistente de Inno Setup 6 funciona en castellano y por usuario, sin elevar privilegios. Requiere Python 3.12 con lanzador py y Tkinter instalado previamente, además de Internet para dependencias. No es un paquete offline ni incluye Python.

La distribución se instala en %LOCALAPPDATA%\ERP360 Distribution. El motor deploy.py mantiene releases, datos y backups en %LOCALAPPDATA%\ERP360. Se comprueba el intérprete, se registra el progreso y se trata como error cualquier código de salida no satisfactorio de deploy.py. El instalador no inicializa datos ni crea credenciales automáticamente. Los accesos directos abren el Centro de Administración. No se registra el servicio nativo ni se cambia la configuración LAN o TLS existente.

Antes de actualizar, detener todos los procesos y deshabilitar temporalmente los inicios automáticos. Si falla la instalación, revisar el registro de Setup y la copia preventiva. La desinstalación es deliberadamente de la distribución: conserva la instalación versionada, datos, copias, configuraciones y herramientas de administración. No usar la desinstalación como borrado de datos ni como retirada de un servicio Windows.

## Compilación

En Windows, con Inno Setup 6 instalado, ejecutar desde el repositorio:

```powershell
.\installer\build.ps1
```

El script deriva la versión de app.py, prepara una carpeta temporal con una lista limitada de código, recursos estáticos y dependencias, compila el EXE y calcula su SHA-256. No firma el EXE. La acción Windows installer construye el paquete, prueba instalación, actualización y desinstalación en un runner limpio y publica el artefacto únicamente si pasa. El artefacto CI no es una publicación comercial. Pendiente comprobar la ejecución real y validar el asistente visual.

La edición Server con cuenta de servicio, ACL, HTTPS, licencia, instalación offline y paquete portable sigue pendiente de integración gráfica. No confundir la fase de instalación con la validación fiscal o comercial.

## Edición autónoma experimental

El artefacto ligero 16695827285 de la ejecución 49161690800 superó instalación, actualización y desinstalación. La opción -Offline del compilador prepara un runtime privado de CPython 3.12 x64 con Tcl/Tk y biblioteca estándar, a partir del Python completo del runner, junto a ruedas binarias de las dependencias. Se conserva LICENSE.txt del runtime. El instalador autónomo usa su intérprete incluido y pip aislado con --no-index y --find-links; no requiere Python global ni descarga de dependencias durante el proceso. Los runtimes quedan en ERP360/runtimes fuera de la distribución; cada instalación conserva su propio entorno, incluso tras desinstalar el paquete. No se eliminan runtimes antiguos automáticamente. La compilación requiere Internet. Es un empaquetado experimental, no una distribución portable oficialmente soportada de CPython; requiere comprobar ejecución en Windows limpio sin Python global, inventario de licencias de dependencias, actualización de seguridad, tamaño y firma. CI ejecuta ambas ediciones en runners con Python instalado; no demuestra ausencia completa de red ni ausencia de Python global. Pendiente nueva regresión.
