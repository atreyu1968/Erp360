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
