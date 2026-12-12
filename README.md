# ERP360 Business Suite · v0.5.0-alpha.3

Versión de desarrollo de un ERP comercial. No es una versión apta todavía para explotación comercial o emisión de facturas fiscales. Conserva la estética azul noche/violeta/turquesa del prototipo v0.1.

## Instalación local (Windows 10/11)

1. Instalar Python 3.11 o 3.12 y marcar la opción de añadir Python al PATH.
2. Extraer todo el ZIP a una carpeta propia (por ejemplo, `C:\ERP360`).
3. Ejecutar `INICIAR_WINDOWS.bat`. En el primer inicio se descargan dependencias desde Internet. Dejar abierta la ventana de consola mientras se utiliza el programa.
4. Abrir http://127.0.0.1:8000. Crear el superadministrador con una contraseña propia de al menos 12 caracteres. Hacerlo localmente antes de habilitar cualquier acceso de red.
5. En Empresas, crear una organización indicando el correo de su administrador y una contraseña inicial si es un usuario nuevo. Si se emplea el mismo correo que el superadministrador, también recibirá permisos de esa empresa. Cerrar sesión y entrar como administrador de empresa si se empleó otro correo.
6. Crear clientes, proveedores y artículos. En Ventas, crear un presupuesto con varias líneas y convertirlo sucesivamente en pedido, albarán y borrador de factura. No tienen validez fiscal.

## Linux / instalación manual

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

La base se crea en `data/erp.sqlite3`. No se incluyen usuarios ni datos de ejemplo. Para copias consistentes, detener el servidor antes de copiar la carpeta `data`, o utilizar la API de copia de seguridad de SQLite. No usar la base directamente desde una carpeta de red. Para pruebas de red local, cambiar el host a `0.0.0.0` únicamente en una red controlada y tras la configuración inicial; proteger con HTTPS mediante proxy y configurar `ERP_SECURE_COOKIE=1`. No publicar esta versión en Internet. El navegador no accede directamente a SQLite.

## Capacidades de esta versión

- Alta de empresas; acceso a empresas por pertenencia explícita. El superadministrador no puede consultar registros internos sin una pertenencia.
- Inicio/cierre de sesión, contraseñas con scrypt y sal aleatoria, cookies HttpOnly/SameSite, sesiones con caducidad de ocho horas y protección básica de solicitudes de escritura.
- Roles: administrador, ventas, compras y consulta. Consulta de registros empresariales disponible a miembros; creación restringida por rol. Alta de usuarios y asignación a empresas. Un usuario puede pertenecer a varias empresas.
- Alta, consulta, edición y archivo de clientes, proveedores y productos. Fichas ampliadas, centros de trabajo y perfil empresarial.
- Documentos comerciales de varias líneas; precios e impuestos conservados por línea; cálculo con enteros en céntimos y redondeo decimal; conversión sin duplicados. Referencia interna, no numeración fiscal. Tipos impositivos introducidos manualmente, sin validación normativa.
- Panel con datos reales de la empresa y auditoría básica de altas y conversiones.
- Diseño adaptable, tema oscuro, búsqueda en vista y formularios emergentes.

## Pruebas

```sh
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

La prueba integrada crea dos empresas y usuarios, comprueba los permisos, bloquea referencias cruzadas entre empresas, verifica una operación de 1.200 € más 7 % (1.284 €), convierte documentos, impide conversiones repetidas y comprueba la persistencia y el cierre de sesión. El JavaScript se ha comprobado sintácticamente con Node. No se ha realizado una auditoría de seguridad independiente, prueba de carga ni validación visual completa en navegador.

## Siguiente desarrollo

1. Recuperación de contraseñas, protección frente a intentos de acceso y copias automatizadas.
2. Compras, inventarios, almacenes y movimientos, control de existencias y devoluciones.
3. Facturación legal española, series y rectificativas, requisitos SIF/VERI*FACTU, facturación electrónica y validación tributaria aplicable a IVA e IGIC; no habilitar emisión hasta completar y verificar.
4. Tesorería, contabilidad PGC, fiscalidad, RRHH, nóminas, portales y otros módulos.
5. PostgreSQL para explotación multiusuario comercial, pruebas de concurrencia y seguridad, despliegue TLS, monitorización y mantenimiento. SQLite es únicamente la base de desarrollo inicial.

No hay conexión con AEAT/ATC, bancos, Seguridad Social ni terceros. Repositorio oficial: https://github.com/atreyu1968/Erp360. Revisar requisitos legales, protección de datos, controles de seguridad y operaciones antes de cualquier puesta en producción.

## Novedades 0.3

- Permisos por módulo (sin acceso, lectura o escritura), con comprobación en servidor.
- Revocación de membresías y protección del último administrador.
- Centros de trabajo asociados a los documentos de ventas.
- Migración automática del esquema de la versión 0.2 al arrancar. Antes de actualizar, detener el servidor y ejecutar `python backup.py` desde la carpeta antigua (copiar antes el script si no existe). Conservar la copia fuera del directorio de instalación.
- Pruebas automatizadas: `python -m pytest -q` (instalar también pytest).

## Novedades 0.4 alfa 1

- Almacenes independientes por empresa, vinculables a un centro.
- Pedidos de compra multilínea, costes e impuestos manuales; cancelación y recepción íntegra, una sola vez.
- Libro de movimientos: entrada, salida, traspaso entre almacenes; cantidades en milésimas y sin stock negativo.
- Expedición íntegra explícita de albaranes de venta. Crear o convertir un albarán no descuenta existencias automáticamente.
- Permisos nuevos: compras y almacén. El administrador tiene acceso completo, el perfil compras tiene escritura en ambos; los permisos personalizados anteriores no ganan nuevos accesos automáticamente.
- Migración a esquema 4: realizar copia de seguridad antes de arrancar la actualización.
- Pruebas de regresión incluidas en tests/test_v04.py. No implica certificación ni validación comercial.

Pendiente: tarifas por proveedor, inventario con recuento formal, lotes y números de serie, valoración FIFO/PMP, alertas, edición de almacenes, idempotencia de movimientos manuales y pruebas de concurrencia/seguridad. Las ventas pueden continuar hasta borrador de factura sin expedición; no es un sistema fiscal ni contable.

## Novedades 0.4 alfa 2

Recepciones parciales por línea, referencia del albarán de proveedor, histórico de recepciones y cantidades pendientes. El pedido se cierra al recibir todas las líneas. Se rechazan sobreentregas, líneas ajenas y cancelaciones con mercancía recibida. La clave de solicitud evita duplicar una recepción cuando se reintenta con los mismos datos. La migración 5 conserva existencias anteriores y completa las cantidades de los pedidos ya recibidos sin crear nuevos movimientos. Antes de actualizar, realizar copia de seguridad. Las recepciones históricas de alfa 1 se conservan en el libro de movimientos, sin generar fichas de recepción retroactivas. Pruebas incluidas, ejecución pendiente de verificar.

## Novedades 0.4 alfa 3

Devoluciones físicas de clientes y a proveedores vinculadas al movimiento original, incluso recepciones anteriores. Se controla el límite acumulado de devolución, la existencia disponible en almacén, la separación de empresas y los permisos de almacén y compras/ventas. El mismo identificador de solicitud no duplica el movimiento. Las devoluciones no reabren pedidos ni modifican sus cantidades históricas, no generan abonos, facturas rectificativas ni asientos. Listado de los 200 movimientos elegibles y las 200 devoluciones más recientes, pendiente de paginación. Migración automática al esquema 6; realizar copia previa. Pruebas incluidas, ejecución pendiente.

## Novedades 0.4 alfa 4

Tarifas de proveedor por artículo y tramo mínimo, referencia externa, descuento porcentual, plazo de entrega y precio neto. En compras, se aplica en servidor el mayor tramo elegible por línea, salvo precio manual explícito. Sin tarifa activa se usa el coste de catálogo; si existe tarifa pero no se alcanza el mínimo, se exige ajustar cantidad o introducir precio manual. El precio neto se redondea al céntimo antes de calcular la base. El pedido conserva una copia del precio, descuento, referencia y plazo en el momento de creación. Comparación de tarifas mediante la búsqueda del listado de compras. Migración al esquema 7. Pendiente: familias/subfamilias estructuradas, vigencia por fechas, divisas, pedido mínimo global, validación de cambios concurrentes entre vista previa y guardado, y pruebas de ejecución.

## Novedades 0.4 alfa 5

Familias y subfamilias de dos niveles, marca, fabricante y unidades por embalaje. La clasificación estructurada es independiente del campo libre de familia anterior, que se conserva. Los artículos se clasifican desde su listado. Inventarios físicos parciales por almacén, hasta 100 artículos por recuento: apertura con instantánea de cantidades y revisión por artículo, recuento ciego en el formulario de cierre, regularizaciones mediante movimientos auditados y cancelación sin ajuste. Si hay un movimiento posterior a la apertura en un artículo seleccionado, se rechaza el cierre y se debe repetir el recuento. El listado histórico muestra hasta 200 inventarios. Migración a esquema 8: copia previa. Pendientes: edición de familias, fotos, fichas técnicas, códigos alternativos, recuentos grandes/importación, guardado de recuentos intermedios, lotes, series y valoración. Pruebas incluidas, ejecución pendiente.

## Novedades 0.4 alfa 6

Trazabilidad voluntaria de lotes y números de serie por artículo, fechas de fabricación y caducidad, asignación a stock existente, desasignación, traspaso y salida física trazada con histórico. Una serie solo representa una unidad simultánea. El stock asignado queda protegido de salidas ordinarias; para expedir un albarán o devolver mercancía mediante el circuito anterior, hay que desasignar expresamente las cantidades correspondientes. Todavía no existe vínculo obligatorio de lote/serie a cada línea de recepción, expedición, devolución o inventario; tampoco FEFO ni bloqueo por caducidad. La interfaz indica caducidades vencidas según la fecha local. Migración al esquema 9, realizar copia previa. Pruebas incluidas.

## Novedades 0.4 alfa 7

Informe operativo de existencias FIFO y PMP móvil por artículo y almacén. Los costes unitarios se fijan en las nuevas recepciones desde el precio neto del pedido y, opcionalmente, en las entradas manuales. Los traspasos conservan el coste de salida según cada método. Las devoluciones de clientes recuperan el coste medio de la salida original cuando se conoce (no una capa FIFO específica); las devoluciones a proveedores consumen existencias según el método, no por identificación económica del lote. Los ajustes positivos sin coste y todos los movimientos previos a esta migración pueden generar valor desconocido. El informe nunca sustituye un coste ausente por cero. En FIFO la incertidumbre desaparece cuando se consumen las capas desconocidas; en PMP, al vaciarse el saldo afectado. Se calculan con fracciones exactas y se redondean los importes mostrados a céntimos. Acceso: lectura de compras y almacén. Migración al esquema 10: realizar copia previa. Limitaciones: no se incluyen gastos accesorios, impuestos no deducibles, deterioros, regularizaciones económicas, política contable global ni asientos de coste de ventas. No hay reconstrucción automática de costes históricos ni cierres de valoración; el informe recalcula todo el historial y no está optimizado para grandes volúmenes. No utilizar como valoración contable definitiva.

## Novedades 0.4 alfa 8

Políticas de existencias por artículo y almacén: seguridad, mínimo, punto de pedido, máximo y plazo de suministro. Panel de alertas y necesidades de reposición. La posición proyectada suma existencias físicas y cantidades aún pendientes de recepcionar en pedidos de compra abiertos; no descuenta compromisos de venta, stock bloqueado ni lotes caducados. Se propone alcanzar el máximo cuando la posición proyectada es igual o inferior al punto de pedido. La alerta prioriza la situación física (sin stock, bajo seguridad, bajo mínimo) antes de la reposición o exceso proyectados. La cobertura y demanda durante el plazo se estiman con expediciones comerciales brutas de los últimos 30 días, sin ajustar devoluciones, estacionalidad ni ventas no expedidas. No se crean pedidos automáticamente. Permisos: lectura de compras y almacén, escritura de almacén para políticas. Migración al esquema 11, copia previa. Pendientes: pedidos comprometidos, previsiones, reposición agrupada por proveedor, mínimos y múltiplos de compra y aprobación de propuestas.

## Novedades 0.4 alfa 9

Asistente en Compras: calcula propuestas a partir de políticas de reposición y compras pendientes, compara tarifas activas de proveedores activos por coste total sin impuesto o por plazo, ajusta cantidades al tramo mínimo cuando necesario y muestra el exceso respecto a la necesidad. No incrementa cantidades para alcanzar descuentos superiores. El usuario puede elegir otro proveedor de la lista y aprobar hasta 100 líneas; se crean pedidos pendientes agrupados por proveedor y almacén en una transacción. No se envían automáticamente. Sin tarifa aplicable no se propone compra automática. Se revalidan todas las propuestas seleccionadas antes del guardado y una clave de aprobación evita duplicados al reintentar. Permisos: lectura de compras y almacén, escritura de compras para aprobar. Migración al esquema 12, copia previa. Limitaciones: no se descuentan ventas comprometidas, ni se incluyen portes, pedido mínimo global, múltiplos de embalaje, fechas de vigencia ni previsiones estacionales. No hay propuestas persistentes antes de aprobar; se recalculan al abrir el asistente.

## Novedades 0.4 alfa 10

Importación CSV UTF-8 con separador punto y coma, cabecera fija y plantilla descargable, hasta 2000 artículos/2 MB. Admite coma o punto decimal sin separador de miles. Vista previa de altas y cambios, actualización opcional, transacción única y rechazo si cambia el catálogo revisado. Conserva IDs, clasificación estructurada y movimientos; no elimina ni desarchiva productos. Exportación de campos básicos, con prefijo de seguridad para textos que podrían ejecutarse como fórmulas en hojas de cálculo (no es una copia de seguridad ni ida y vuelta exacta para esos textos). No exporta tarifas, inventarios ni clasificación estructurada. Búsqueda exacta por referencia o código de barras, compatible con lectores USB en modo teclado, sin asumir unicidad. Impresión individual de etiquetas EAN-13 con dígito de control válido; otros códigos se imprimen solo como texto. Pendiente comprobar impresión y lectura con dispositivos físicos, etiquetas masivas, Code 128, QR, GS1, migración de clientes/proveedores y otros formatos. Migración al esquema 13; copia previa.

## Novedades 0.4 alfa 11

Reservas completas de pedidos de venta en un único almacén, con stock libre no identificado por lotes/series. Una reserva activa se libera expresamente o se consume al expedir el albarán derivado, en la misma transacción de salida. Se protegen las cantidades reservadas en todos los movimientos físicos y asignaciones de trazabilidad. El stock muestra físico, reservado, identificado y libre. Planificación y propuestas de aprovisionamiento descuentan las reservas activas; todavía no incluyen pedidos sin reserva, lotes vencidos ni previsiones. No hay reservas parciales, caducidad automática, asignación documental de lotes/series ni FEFO. Una reserva no se consume al convertir el pedido a albarán o borrador de factura, solo al expedir. Migración al esquema 14; realizar copia previa. Pruebas incluidas.

## Novedades 0.4 alfa 12

Expedición de albaranes con selección FEFO voluntaria. Vista previa de lotes y números de serie por línea, orden de caducidad ascendente (sin fecha al final), exclusión de identificadores vencidos según fecha UTC del servidor y uso de stock libre sin identificar para completar cantidades. La confirmación recalcula y compara la selección; las salidas físicas, los eventos de trazabilidad y el consumo de reservas se registran en una única transacción. Consulta de identificadores por albarán. Los movimientos con identificadores asociados bloquean la devolución ordinaria hasta implementar la devolución trazada. No se incluye aún identificación por línea de recepción, selección manual de identificadores, reservas trazadas ni trazabilidad obligatoria por artículo. Las desasignaciones manuales y salidas no comerciales conservan su circuito previo; no constituyen un bloqueo general de mercancía caducada. Migración al esquema 15; copia previa.

## Novedades 0.4 alfa 13

Recepciones parciales con asignación opcional de identificadores previamente registrados por artículo, cantidad por lote y unidad por serie. El movimiento de entrada, identificación y recepción quedan vinculados en la misma transacción. Consulta en el pedido de compra. Devoluciones trazadas de clientes y a proveedores vinculadas al movimiento original, con cantidades acumuladas máximas por identificador y para el componente sin identificar. Las series no pueden duplicarse simultáneamente; en devoluciones a proveedor se exige saldo identificado en el almacén original. La devolución a proveedor se basa en el saldo agregado del identificador, no en la procedencia física de cada unidad de un lote. No se generan facturas rectificativas ni asientos. Los lotes vencidos devueltos permanecen identificados y se excluyen del FEFO, pero no existe cuarentena general. No se reconstruye la trazabilidad de movimientos antiguos. Migración al esquema 16; copia previa. Pendiente: reservas por identificador, obligatoriedad por artículo, retirada de producto y pruebas físicas.

## Novedades 0.4 alfa 14

Panel de calidad y alertas de caducidad (30 días por defecto, API de 0 a 365 días). Cuarentena global del identificador dentro de la empresa, con motivo y auditoría de bloqueo/liberación. FEFO, planificación y aprovisionamiento excluyen identificadores bloqueados o vencidos; las salidas ordinarias ya excluyen toda mercancía identificada. Se impiden desasignaciones y salidas manuales de identificadores bloqueados/vencidos; se admiten traspasos trazados y devoluciones a proveedor. La liberación de cuarentena no elimina el bloqueo por caducidad. Informe de retirada con clientes, albaranes, devoluciones y recepciones documentadas; no envía avisos y no reconstruye operaciones antiguas sin identificación. Fecha de caducidad según UTC, vencida desde el día siguiente. No hay disposición final de mercancías, reservas específicas por identificador ni trazabilidad obligatoria por artículo; se mantienen pendientes antes del cierre logístico. Migración al esquema 17; copia previa.

## Novedades 0.4 alfa 15

Reservas completas por identificador mediante selección FEFO previa y confirmada. La expedición FEFO de un albarán derivado utiliza exactamente los identificadores de su reserva, sin sustituirlos si están bloqueados o caducados. El usuario debe liberar y revisar la reserva en ese caso. Los movimientos trazados y devoluciones a proveedor no consumen cantidades reservadas. Las reservas identificadas computan como compromiso de venta, sin descontarse dos veces de la mercancía libre sin identificar. Se admite reserva íntegra sin identificar o íntegra identificada, no reservas mixtas ni parciales. Se corrige el error SQL de liberación de cuarentena detectado en CI de alfa 14 (columna trace_id). Migración a esquema 18; copia previa. Pendiente trazabilidad obligatoria por artículo, selección manual y pruebas de concurrencia.

## Novedades 0.4 alfa 16

Política por artículo: voluntaria (valor inicial), lote obligatorio o serie obligatoria. Solo se puede cambiar de política con saldo físico cero en todos los almacenes. Requiere escritura de artículos y almacén. Las recepciones identificadas deben cubrir toda la cantidad y el tipo exigido; los movimientos genéricos, expediciones ordinarias, reservas ordinarias, desasignaciones, devoluciones sin identificar y ajustes físicos sin identificación quedan bloqueados. Se permiten expediciones FEFO, reservas FEFO, movimientos trazados y devoluciones identificadas compatibles con la política. Un inventario físico sin diferencia puede cerrarse; las diferencias necesitan un futuro procedimiento de regularización identificada. No se convierte retroactivamente la trazabilidad histórica; devoluciones antiguas incompatibles requieren intervención controlada, no desactivar la política con existencias. No hay reserva mixta, ajuste de inventario por identificador ni trazabilidad obligatoria en pedidos aún no recibidos/expedidos. Migración al esquema 19; copia previa.

## 0.4 Beta 1 — consolidación técnica

Se inicia la beta técnica, no una versión de producción. Se serializan las altas y ediciones de datos maestros, altas de empresas y usuarios, creación y conversión documental desde la comprobación de permisos mediante BEGIN IMMEDIATE. Nuevas pruebas simultáneas con dos sesiones independientes: reserva competitiva del mismo stock, doble expedición, referencia de producto duplicada y protección del último administrador. Prueba de copia SQLite, restauración en una base aislada, aislamiento empresarial y detección de alteración intencionada de una copia de prueba.

### Diagnóstico local de integridad

Desde el directorio de ERP360, ejecutar:

```sh
python backup.py data/erp.sqlite3
python integrity_report.py data/erp.sqlite3
```

El segundo comando abre una instantánea de lectura, no cambia datos, devuelve JSON y código de salida 0 si las comprobaciones pasan o 1 si detecta incoherencias. Comprueba integridad SQLite, claves foráneas, saldos negativos, duplicación de series, compromisos superiores a existencias, referencias cruzadas entre empresas y cantidades recibidas. Requiere esquema actual. Los identificadores internos del informe no deben divulgarse a terceros. Para restauración real: detener la aplicación, preservar una copia de la base original y sus archivos WAL/SHM, probar primero la copia en un directorio aislado; no sustituir una base activa.

Sin cambio de esquema (19). Pendientes: pruebas de navegador y dispositivos, carga sostenida multiusuario, copias cifradas y restauración operativa, auditoría de seguridad independiente, reservas mixtas y parciales y ajustes de inventario identificados. SQLite debe permanecer en disco local del servidor, no en una carpeta compartida entre terminales. Las terminales acceden mediante HTTP(S) al servidor. No certifica preparación comercial ni fiscal.

## 0.4 Beta 2 — experiencia de usuario

Pestañas de trabajo en Inicio, Artículos, Ventas, Compras y Almacenes; se conserva la sección seleccionada por empresa durante la sesión. Las tablas del área principal disponen de filtros locales, búsqueda general insensible a acentos y paginación de 25, 50 o 100 filas, sin recargar la página. Los encabezados permanecen visibles durante el desplazamiento interno. Formularios más anchos y compactos, acciones inferiores fijas, foco de teclado, bloqueo de cierre/cambio de empresa durante el guardado. Se mantiene la identidad visual y el esquema 19. La paginación se realiza en el navegador; todavía no reduce el volumen descargado ni sustituye la paginación de servidor. Se añade un trabajo CI independiente con Chromium y Playwright, base temporal, pruebas de pestañas, filtros, navegación móvil y separación de empresas; sin datos de producción. Pendientes: ver resultados del navegador y auditoría visual, carga sostenida y paginación de servidor.

## 0.4 Beta 3 — rendimiento del catálogo

Paginación real en el servidor para la pantalla de artículos: 25, 50 o 100 registros, filtro de activos/archivados y búsquedas insensibles a acentos en referencia, descripción, código de barras, familia, marca y política de trazabilidad. La consulta limita resultados y devuelve el total filtrado; las familias se consultan sin descargar todas las clasificaciones. Conserva los endpoints anteriores para otras operaciones. Añade índices de catálogo, movimientos, trazabilidad, pedidos y reservas. Migración a esquema 20; copia previa. Prueba de 5000 artículos y 80 consultas concurrentes con 8 hilos en SQLite local, sin umbrales de latencia que dependan del hardware; los resultados se imprimen en CI. No equivale a carga sostenida de usuarios reales ni certifica una capacidad comercial. Otras pantallas y selectores todavía pueden descargar listas completas. Las búsquedas de subcadenas pueden recorrer el catálogo de la empresa; no se ha añadido un motor de búsqueda de texto completo. La paginación por desplazamiento puede variar si otro usuario modifica los datos entre páginas. Pendiente extender paginación a ventas, compras y stock y medir con volúmenes mayores.

## 0.4 Beta 4 — instalación versionada

Requiere Python 3.11 o posterior e Internet para instalar dependencias. Desde una copia nueva del repositorio, ejecutar `INSTALAR_WINDOWS.bat` en Windows (destino predeterminado %LOCALAPPDATA%\\ERP360), o `python3 deploy.py install --target ~/erp360` en Linux. Para iniciar, ejecutar `ARRANCAR_INSTALADO.bat` o `python3 ~/erp360/deploy.py start --target ~/erp360`. Navegador: http://127.0.0.1:8000. Para actualizar, detener el servidor con Ctrl+C, obtener el código nuevo en otra carpeta y repetir install con el mismo destino. No copiar una carpeta de programa encima de los datos. El sistema instala un entorno independiente por versión, genera copia SQLite, comprueba migración e integridad en copia temporal y activa la versión mediante manifiesto. En el arranque verifica el esquema real y rechaza versiones anteriores a la base; realiza otra copia si debe migrar. No cambia la base de producción durante install. Las versiones previas quedan conservadas, pero no se admite reversión automática de esquema. El bloqueo protege procesos iniciados con deploy.py, no servidores lanzados directamente por uvicorn; deben detenerse manualmente antes de instalar o actualizar. Los comandos backup y check requieren que el servidor administrado esté detenido. Las copias no están cifradas: restringir permisos del directorio y protegerlo.

Para LAN de confianza, tras configurar el superadministrador localmente: `python deploy.py start --target RUTA --host 0.0.0.0`. Restringir puerto 8000 en el cortafuegos a terminales autorizadas; no publicar directamente en Internet. Para acceso remoto, configurar un proxy HTTPS y usar --secure-cookie. No instala un servicio de Windows ni systemd ni un EXE firmado; el servidor corre en primer plano. La BD SQLite queda en disco local, nunca en carpeta compartida. Prueba de instalación y actualización añadida a CI Windows/Linux. Sin cambio de esquema (20). Pendiente: comprobar los resultados de CI, prueba de instalación física, automatización del servicio y auditoría de seguridad.

## 0.5 Alfa 1 — preparación de facturación

Nuevo módulo Facturación con permisos propios (administradores; otros perfiles sin acceso por defecto, asignable mediante matriz). Series por empresa, código y ejercicio; ordinarias, rectificativas y simplificadas configurables, pero solo preparación de borradores ordinarios. Importa una vez cada documento factura_borrador de Ventas, conserva copia de emisor, cliente, líneas y desglose tributario, muestra avisos de datos incompletos y tipos cero. No se asigna ni consume número fiscal; no hay emisión, envío, PDF fiscal, facturación rectificativa, retenciones, ni registros RRSIF/VERI*FACTU. El impuesto se toma del documento comercial y del régimen empresarial, sin validación legal de tipos/exenciones. Las preparaciones no tienen edición ni regeneración todavía; cambiar datos maestros no altera el histórico. El número inicial es solo configuración prevista. Migración a esquema 21, instalador actualizado. Referencia normativa para diseño futuro: RD 1619/2012, https://www.boe.es/buscar/act.php?id=BOE-A-2012-14696 . No utilizar para emitir facturas reales.

## 0.5 Alfa 2 — edición y revisiones de borradores

Edición de conceptos, cantidades, precios, impuestos y descuento porcentual por línea. Retención manual única sobre la suma de las bases netas de las líneas seleccionadas. Cálculo en servidor con Decimal y céntimos: base neta redondeada por línea, cuota redondeada por línea, agrupación por tipo, retención redondeada sobre base seleccionada, líquido = total con impuesto menos retención. Conservación de la revisión anterior y motivo obligatorio; control optimista de concurrencia, consulta histórica por empresa. No altera ventas ni stock; no modifica emisor ni cliente, no emite facturas ni consume numeración. No valida fiscalmente tipos, descuentos o retenciones; no incluye descuentos globales, retenciones múltiples ni actualización de datos fiscales. Migración a esquema 22, instalador actualizado. Pendientes: PDF, fiscalidad especial, numeración y registros de emisión.

## 0.5 Alfa 3 — clasificación fiscal de líneas

El editor distingue operaciones sujetas no exentas (incluido tipo cero justificado), exentas, no sujetas, inversión del sujeto pasivo y clasificación pendiente. Para las operaciones sin repercusión, se exige cuota y recargo cero y fundamento fiscal manual. Los tipos cero anteriores sin clasificación conservan el estado pendiente. Recargo de equivalencia manual únicamente para líneas sujetas con IVA positivo, con referencia fiscal obligatoria; se calcula por separado sobre la base neta y se incorpora al total antes de retención. El desglose se agrupa por tratamiento, tipo, recargo y referencia. No se asignan tipos ni recargos automáticamente, ni se verifica la elegibilidad del destinatario, localización, fecha de devengo, validez jurídica de la referencia o régimen de la operación. Se conserva el impuesto configurado en la empresa; no se soportan operaciones mixtas IVA/IGIC ni se deduce automáticamente el impuesto a partir del domicilio. Referencias de diseño: RD 1619/2012 art. 6 (https://www.boe.es/buscar/act.php?id=BOE-A-2012-14696), Ley 37/1992 (https://www.boe.es/buscar/act.php?id=BOE-A-1992-28740), Agencia Tributaria Canaria (https://www3.gobiernodecanarias.org/tributos/atc/es/w/igic-impuesto-general-indirecto-canario-). No se generan facturas ni registros fiscales reales. Sin cambio de esquema 22; los nuevos campos se almacenan en snapshots JSON.

## 0.5 Alfa 4 — previsión de cobros

Vencimientos manuales (hasta 24), formas de pago, observaciones y motivo de revisión. La suma debe coincidir con el líquido, incluidos recargos y retenciones. Fechas desde la fecha del documento; importes en céntimos. La edición simultánea se controla mediante revisión. Si cambia el líquido del borrador, se invalida la previsión y se conserva la anterior en el historial. Una lista vacía elimina el plan. No registra cobros efectivos, deudas, mandatos SEPA ni conciliaciones. Sin cambio de esquema (22). Se corrige el caso de prueba fiscal de IVA, que utilizaba una empresa IGIC.

## 0.5 Alfa 5 — PDF de borradores con imagen corporativa

Descarga de borradores y revisiones históricas en PDF A4 desde Facturación. Cabecera y pie en todas las páginas con indicación obligatoria BORRADOR NO FISCAL y NO VÁLIDO COMO FACTURA; tablas multipágina, identidad histórica, líneas, desglose fiscal, recargos, retenciones, líquido, vencimientos y avisos. Configuración de color, logotipo PNG/JPEG (500 KB, 4 megapíxeles, normalizado y sin metadatos) y texto de cierre por empresa; requiere escritura de facturación y empresa. La apariencia de los PDF históricos se regenera con la configuración visual actual, no se archiva el fichero PDF original. Descarga autenticada por empresa, sin almacenamiento público ni caché. Sin firma electrónica, QR fiscal, emisión ni envío. Esquema 23; instalar dependencias nuevas mediante el procedimiento de actualización. ReportLab 4.4.10. Pruebas de contenido, multipágina, historial y aislamiento añadidas. No se ha certificado el diseño para todas las escrituras internacionales.

## 0.5 Alfa 6 — agrupación y recurrencia

Agrupación manual de 2–30 documentos comerciales de tipo factura_borrador, mismo cliente, centro y ejercicio, hasta 100 líneas; no se agrupan directamente albaranes. Enlaces únicos de origen, migración de preparaciones previas, repetición idempotente y prevención de doble preparación. Contratos de precio fijo con 1–30 conceptos, frecuencia mensual/trimestral/semestral/anual, fecha ancla ajustada al último día del mes, pausa/reactivación y generación manual de un periodo vencido. Se requiere serie ordinaria del ejercicio, mismo código; clientes activos; no se consume numeración. Se crea documento comercial de origen sin movimiento de stock y preparación no fiscal, atómicamente. No hay envío ni programación automática, edición del contrato ni generación masiva, descuentos/retenciones/recargo en plantilla inicial; se editan en cada borrador. Sin detección de contratos comercialmente duplicados. Esquema 24, instalador actualizado. Pendiente validación técnica de la nueva versión.

## 0.5 Alfa 7 — borradores especiales

Preparación de candidatos a factura simplificada desde documento comercial con cliente identificado; sin validación legal de límites y actividad. Simulación de reversión total negativa de una revisión de borrador ordinario o simplificado, con serie rectificativa del ejercicio actual, motivo y referencia al original; no modifica ni anula el original, ni permite edición o vencimientos sobre la reversión. No son rectificaciones fiscales ni facturas emitidas; sin devoluciones reales, rectificaciones parciales ni facturas simplificadas anónimas. Esquema 25. Corrección del fallo de sintaxis en billingView introducido en Alfa 6. Pendiente revalidación.

## 0.5 Alfa 8 — laboratorio de integridad

Cadena local SHA-256 de instantáneas de revisiones de borradores. Identificadores LAB separados de la numeración fiscal, secuencia por empresa y contador por serie, bloqueo transaccional, repetición idempotente, consulta y verificación de contenido, secuencia y orden temporal. Triggers impiden actualización y borrado ordinarios; un administrador de la base puede eliminarlos o reconstruir la cadena, por lo que no equivale a protección criptográfica externa ni acredita inalterabilidad legal. Verifica toda la cadena antes de anexar; coste lineal, no optimizado para grandes volúmenes. Sin emisión, XML AEAT, QR fiscal, firma o envío. La huella usa JSON canónico interno, NO el algoritmo reglamentario de AEAT. Referencias de diseño: Orden HAC/1177/2024 (https://www.boe.es/buscar/act.php?id=BOE-A-2024-22138) y documentación técnica oficial (https://sede.agenciatributaria.gob.es/Sede/iva/sistemas-informaticos-facturacion-verifactu/informacion-tecnica/algoritmo-calculo-codificacion-huella-hash.html). Esquema 26. No usar como sistema fiscal de producción.

## 0.5 Alfa 9 — primera adaptación técnica VERI*FACTU (ensayo local)

Implementación de la cadena de campos y SHA-256 para alta y anulación conforme al documento de la AEAT v0.1.2, 27/08/2024, apartados 3, 5 y 6: https://www.agenciatributaria.es/static_files/AEAT_Desarrolladores/EEDD/IVA/VERI-FACTU/Veri-Factu_especificaciones_huella_hash_registros.pdf . Tres vectores públicos de referencia, comprobación de salida esperada, consulta desde Facturación > Laboratorio > Ensayo AEAT, informe XML propio explícitamente no remitible. Se conserva la representación léxica de importes usada en XML; no se usa el hash JSON de la cadena LAB. No se conectan datos de empresas, certificados, servicios externos ni números fiscales reales. No implementa eventos, XSD oficial, SOAP, QR, remisión o respuestas; no acredita cumplimiento normativo. Esquema 26 sin cambios. Próxima etapa: generación de mensajes oficiales y validación XSD con datos de pruebas autorizados.

## 0.5 Alfa 9.1 — XML de ensayo y validación XSD local

Facturación > Laboratorio > XML y XSD. Generación de dos altas F1 y una anulación encadenadas, con identidades deliberadamente inválidas y aviso NO REMITIR; descarga del cuerpo de la petición y envoltura SOAP 1.1. Sin conexiones tributarias. Referencia: AEAT, Descripción de servicios web v1.0.3 (28/07/2025), y XSD oficiales: https://sede.agenciatributaria.gob.es/Sede/iva/sistemas-informaticos-facturacion-verifactu/informacion-tecnica/esquemas.html .

Para validar, descarga los XSD oficiales con acceso autorizado y deposita SuministroLR.xsd, SuministroInformacion.xsd y xmldsig-core-schema.xsd (W3C: https://www.w3.org/TR/xmldsig-core/xmldsig-core-schema.xsd) en una carpeta local de solo escritura administrativa. Define ERP_VF_XSD_DIR con su ruta absoluta antes de arrancar (Windows PowerShell: `$env:ERP_VF_XSD_DIR = 'C:\\ERP360\\aeat_xsd'`). Alternativamente ejecuta `python verifactu_xml.py --schemas RUTA` en el entorno virtual instalado. El validador no descarga esquemas, restringe dependencias y muestra SHA-256 de los ficheros locales; no autentica su origen. Los esquemas no se incluyen en el repositorio. Sin ellos se informa de ausencia, no de éxito. Las pruebas unitarias utilizan esquemas reducidos propios para probar el mecanismo, no sustituyen la comprobación oficial. Validación de estructura del cuerpo XML, no del sobre SOAP ni de las reglas de negocio. No se conectan borradores reales, certificados ni envío. Esquema 26. Nueva dependencia lxml.

## 0.5 Alfa 9.2 — QR de ensayo

Facturación > Laboratorio > QR de ensayo. Conforme a las características técnicas descritas en el documento AEAT v0.5.0 (10/12/2025), se construye una URL del portal de pruebas con los cuatro parámetros obligatorios, codificación UTF-8 y escape de caracteres ASCII reservados, fecha DD-MM-AAAA e importe exacto en céntimos. QR nivel M; hoja PDF vectorial con matriz de 35 mm y espacio blanco de 6 mm alrededor. Vista previa y descargas PNG/PDF autenticadas. NIF fijo deliberadamente inválido, sin acceso a borradores o datos reales. No se envían peticiones de red a Hacienda; si un usuario escanea el QR con su dispositivo, este podría abrir el portal de pruebas. No se incorpora QR a los borradores comerciales ni la leyenda de factura verificable. Pruebas independientes de decodificación PNG con zxing-cpp y contenido PDF. Esquema 26. Referencia: https://sede.agenciatributaria.gob.es/Sede/iva/sistemas-informaticos-facturacion-verifactu/informacion-tecnica/caracteristicas-qr-especificaciones-servicio-cotejo-factura.html . Validación física de impresión y cotejo externo pendientes.

## 0.5 Alfa 9.3 — custodia local de certificados

Solo administración de empresa: Facturación > Laboratorio > Certificado digital. Importación P12/PFX mediante CLI local, no por navegador. El operador de servidor debe verificar titularidad y autorización del certificado. Con la versión instalada y migrada, ejecuta desde el directorio de la versión activa usando su Python del entorno virtual:

```powershell
python certificate_vault.py init-key --path C:\\ERP360-secrets\\master.secret
$env:ERP_CERT_KEY_FILE = 'C:\\ERP360-secrets\\master.secret'
$env:ERP_DB = 'RUTA_ABSOLUTA_A_LA_BASE_INSTALADA'
python certificate_vault.py import --company 1 --file C:\\ruta\\certificado.pfx
python certificate_vault.py verify --company 1
```

Crea antes la carpeta externa y restringe ACL a la cuenta de servicio y administradores autorizados (Windows no aplica chmod POSIX); en Linux la clave requiere permisos 0600. Usa las mismas variables al arrancar ERP360 y protege la clave separadamente de las copias SQLite. Importación solicita contraseña sin eco; no persiste contraseña original. El PKCS12 se normaliza y cifra con AES-256-GCM, nonce aleatorio y AAD ligado a empresa. No exporta claves privadas. `--replace` sustituye explícitamente un certificado existente. Registro de eventos, huella y fechas, aviso de renovación a 30 días y retirada desde la interfaz. Copias de seguridad pueden conservar material cifrado: retirada no equivale a revocación ni borrado forense. Sin rotación de clave maestra, HSM, validación de cadena de confianza, comprobación OCSP/CRL ni verificación automática de titularidad. Un administrador del servidor con acceso a base y clave puede descifrar; no es una bóveda certificada. Sin conexiones tributarias ni emisión fiscal. Esquema 27.

## 0.5 Alfa 9.4 — diagnóstico TLS de preproducción

Facturación > Laboratorio > Conexión AEAT (administradores). Diagnóstico local de descifrado y vigencia; no conecta desde navegador. Destinos fijos `prewww1.aeat.es` (normal) y `prewww10.aeat.es` (sello), según descripción de servicios web AEAT v1.0.3, p.45: https://sede.agenciatributaria.gob.es/static_files/AEAT_Desarrolladores/EEDD/IVA/VERI-FACTU/Veri-Factu_Descripcion_SWeb.pdf . Desde la versión activa, con ERP_DB y ERP_CERT_KEY_FILE absolutos configurados, un operador autorizado puede ejecutar `python verifactu_connection.py --company 1 --type normal --confirm-preprod` (o `--type sello`). Se requiere confirmación expresa porque la negociación TLS podría presentar el certificado público al servidor remoto. TLS 1.2 o superior, verificación de CA y hostname, timeout de socket 10 s; no hay HTTP, SOAP, redirect, proxy ni URL arbitraria. Se carga un PEM temporal cifrado con contraseña aleatoria dentro de la carpeta protegida de la clave maestra, se elimina tras cargar el contexto; proteger ACL también en Windows. No acredita autenticación de cliente aceptada ni autorización tributaria. No se ha ejecutado una conexión real ni se han utilizado certificados reales; pruebas con mocks y certificado sintético. Sigue pendiente XSD oficial, remisión autorizada, análisis de respuestas y auditoría. Esquema 27.

## 0.5 Alfa 9.5 — cola persistente de ensayo VERI*FACTU

Facturación > Laboratorio > Cola de ensayo (administradores de empresa). Cada trabajo guarda exclusivamente el SOAP ficticio de Alfa 9.1, SHA-256, estado, contador y próximo intento. Clave de petición única por empresa, bloqueo transaccional y control optimista de intentos; el historial no puede actualizarse o eliminarse por las operaciones ordinarias. Respuestas JSON internas simuladas: Correcto, AceptadoConErrores, Incorrecto y resultado global; códigos LAB propios, no son códigos oficiales. Escenario sin respuesta conserva el mismo XML; reintento manual tras 60 segundos, hasta cinco intentos sin respuesta; revisión manual al agotar el límite. Un resultado terminal no se reenvía. Este límite es exclusivo del laboratorio, no una política reglamentaria de producción. No hay envío, recepción, parser SOAP de respuestas reales, scheduler, CSV oficial, subsanación fiscal ni control global de flujo AEAT. Referencia de estados: https://sede.agenciatributaria.gob.es/static_files/AEAT_Desarrolladores/EEDD/IVA/VERI-FACTU/Veri-Factu_Descripcion_SWeb.pdf . Esquema 28. Pendiente validación oficial XSD y pruebas de comunicación autorizadas.

## 0.5 Alfa 9.6 — diagnóstico de preparación

Facturación > Laboratorio > Auditoría técnica (administradores). Informe de solo lectura por empresa y exportación JSON: coherencia de origen, series, contratos, reversiones y enlaces, importes, revisiones, huellas y estados de cola, cadena LAB, vectores oficiales, XSD local y certificado. No contiene claves privadas ni identidades fiscales de clientes. Los controles son internos y no prueban cumplimiento normativo. El informe siempre identifica bloqueos de producción; no emite declaración responsable. La revisión de requisitos está en AUDITORIA_FACTURACION.md. Esquema 28 sin cambios.

## 0.5 Alfa 9.7 — motor de emisión aislado

Facturación > Laboratorio > Emisión de ensayo (administradores). Altas F1 sintéticas con base en céntimos, IVA 21 % o IGIC 7 % ilustrativos e identidades fijas inválidas. Numeración LAB por empresa, impuesto y año; secuencia común de altas/anulaciones por empresa. Transacción única, claves de petición idempotentes, registro y XML inmutables, anulación vinculada sin consumir otro número ni modificar el alta. Huella con el algoritmo AEAT previamente ensayado; comprobación de secuencia, importes, identidad, huella y contenido XML. Descarga NO REMITIR. No hay emisión fiscal real, documentos PDF finales, QR asociado, XSD oficial comprobado, remisión o contabilidad. No vincula borradores ni series comerciales; no es una declaración responsable. Esquema 29.

## 0.5 Alfa 9.8 — PDF asociados a la emisión de ensayo

Facturación > Laboratorio > Emisión de ensayo > Ver > Descargar PDF de ensayo. PDF A4 con identidad sintética, número LAB, fecha, base, cuota, total, huella del registro y huella del XML. QR vectorial de 35 mm, margen de 6 mm, nivel M, URL fija de pruebas y parámetros exactos derivados de la instantánea del alta. La anulación genera justificante separado sin QR; no cambia el PDF del alta. Verificación previa de cadena, aislamiento administrativo y descarga sin caché. Render reproducible con ReportLab invariant dentro de la misma versión y dependencias; no se archiva el PDF binario y no se garantiza identidad entre versiones. No incorpora datos de empresas reales ni imagen corporativa editable; no es factura fiscal, no remite, ni acredita cotejo o cumplimiento. Esquema 29 sin cambios. Pendientes validación XSD oficial, impresión física y auditoría externa.

## 0.5 Alfa 9.9 — archivo y recuperación de ensayos

Facturación > Laboratorio > Emisión de ensayo > Exportar expediente ZIP. Los PDF se conservan en SQLite con SHA-256 y origen de archivo: `at_issue` para nuevas altas/anulaciones (transacción única) y `regenerated` para registros migrados, sin afirmar identidad con descargas anteriores. Los PDF se sirven desde el archivo, no se regeneran. La migración 30 verifica la cadena y conserva los registros anteriores; se cancela si hay incoherencias. El ZIP incluye JSON canónico, XML y PDF de cada registro, más manifiesto de huellas, secuencia y cabeza de cadena. Límite 500 registros y 64 MiB de datos. Verificar sin extraer: `python fiscal_lab_export.py expediente.zip`. No importa expedientes ni acredita autenticidad: quien controle todos los archivos puede reconstruir el manifiesto y la cadena. Sin firma externa ni archivo fiscal legal; el verificador usa la implementación XML actual. Para restaurar una instalación, conservar copia SQLite y clave de certificados por separado, usar una copia aislada antes de sustituir la base. Pruebas de rollback, conservación, migración y restauración en SQLite; no se ha restaurado un servidor real. Emisión fiscal y remisión siguen bloqueadas.

## 0.5 Alfa 10.1 — Facturae 3.2.2 de ensayo

Facturación > Laboratorio > Emisión de ensayo > Ver (alta no anulada) > Facturae 3.2.2. Exportación XML sin firma basada en el registro sintético conservado, con desglose IVA/IGIC y opción de tres roles DIR3 ficticios. NIF deliberadamente inválidos; no se consulta el directorio, firma ni remite a FACe. Validación local optativa: descargar el XSD oficial de https://www.facturae.gob.es/formato/ultima-version (guardar como Facturaev3_2_2.xml) y xmldsig-core-schema.xsd de W3C en carpeta administrativa y definir ERP_FACTURAE_XSD_DIR. Se muestran ausencia/error/resultado y huellas de esquemas; no se autentica su origen ni se ha probado con los oficiales. La descarga no exige validez por tratarse de ensayo. No se archiva el XML Facturae ni se genera para altas anuladas. Esquema 30. Para el ámbito B2B, desarrollar UBL EN16931 y sus adaptaciones españolas separadamente, según RD 238/2026 y Orden HAC/1028/2026; Facturae no sustituye la sintaxis UBL exigida por la solución pública. Pendientes firma XAdES, validaciones de negocio, DIR3 reales, FACe, UBL/CII y emisión fiscal.

## 0.5 Alfa 10.2 — recepción Facturae

Facturación > Laboratorio > Facturas recibidas (administrador). Recepción documental local de XML Facturae 3.2.2 individual en EUR, hasta 2 MB y 500 líneas. Vista previa y confirmación de los mismos bytes por SHA-256, coincidencia de NIF destinatario con empresa, duplicidad exacta o conflicto proveedor/serie/número, comprobaciones parciales de sumas con Decimal, estado de validación XSD local y presencia de firma (NO verificada). XML original inmutable mediante triggers, descarga y auditoría. Todo queda pendiente de revisión, incluso si hay incoherencias aritméticas o XSD ausente/no válido. No implica aceptación jurídica, conformidad, contabilización, pago, almacén ni remisión. No soporta lotes, otras versiones o monedas, ni UBL/CII todavía. Los NIF se comparan por texto normalizado, sin verificar su titularidad o dígito de control. Sin verificación XAdES, cadena, revocación ni aprobación de documentos. El archivo puede contener datos personales/comerciales: desplegar solo en servidor autorizado con HTTPS, permisos, copias protegidas y política de conservación; no usar datos reales en GitHub ni entornos de demostración. Esquema 31.

## 0.5 Alfa 10.3 — firma XAdES de laboratorio

Facturación > Laboratorio > Emisión de ensayo > Ver > Facturae 3.2.2 > Firmar ensayo XAdES. SignXML 5.4.0, RSA-2048/SHA-256, firma envolvente, certificado autofirmado efímero generado en memoria y política explícita ficticia `urn:erp360:lab:signature-policy:1`. Se verifica localmente con el certificado conocido recién generado, referencias restringidas y comparación del contenido firmado con el XML original antes de descargar XSIG. No persiste la clave, no usa bóveda de empresa ni firma facturas recibidas. Cada ejecución genera otra firma; no es una política Facturae 3.1 ni firma cualificada, no verifica cadena/revocación ni sello de tiempo acreditado. No se envía a FACe. Referencia oficial https://www.facturae.gob.es/formato/politicas-firma-electronica . La integración de la política oficial y la validación independiente de firmas recibidas quedan pendientes; no se confía en un certificado solo por estar embebido en el XML. Esquema 31.

## 0.5 Alfa 10.4 — relaciones DIR3 y preparación FACe

Facturación > Laboratorio > DIR3 y FACe. Relaciones locales múltiples por cliente activo, oficina contable/órgano gestor/unidad tramitadora, fecha de comprobación manual, edición con revisión optimista, desactivación y prevención de duplicados. Los cambios de códigos invalidan la fecha de revisión. Consulta manual del directorio https://face.gob.es/es/directorio/administraciones . Comprobación de borrador seleccionado y relación del mismo cliente, revisión exacta del borrador, identidad, advertencias, huella de instantánea y diagnóstico JSON NO PRESENTAR. Aviso de revisión anterior a 90 días (criterio interno, no plazo legal). No se valida la existencia ni relación oficial de códigos, no se firma ni genera Facturae real y no se remite a FACe. Los datos del directorio local son responsabilidad del operador. Esquema 32.

## 0.5 Alfa 10.5 — UBL 2.5 B2B de ensayo

Facturación > Laboratorio > Emisión de ensayo > Ver (alta no anulada) > UBL 2.5 de ensayo. XML Invoice UBL 2.5, subconjunto sintético: una línea EUR, tipo 380, identidades inválidas, categoría S para IVA y L para IGIC, TaxScheme VAT, régimen 01 y calificador IVA/IGIC mediante REGI; URL QR de pruebas. Controles internos de correspondencia e importes, huella y descarga. CustomizationID propio `urn:erp360:lab:ubl:1`, nunca perfil oficial. No se afirma conformidad XSD ni EN16931:2026-1 ni SPFE. Referencias: https://docs.oasis-open.org/ubl/UBL-2.5.html ; https://www.boe.es/eli/es/o/2026/10/02/hac1028/con (anexo I) ; https://sede.agenciatributaria.gob.es/Sede/iva/factura-electronica/preguntas-frecuentes/08-solucion-publica-facturacion-electronica.html . Pendientes validadores oficiales, perfil español, factura real, importación UBL/CII, retenciones, recargos, múltiples líneas, rectificativas, firma y comunicaciones. No se conserva el XML UBL binario. Esquema 32 sin cambios.

## 0.5 Alfa 10.6 — estados B2B de ensayo

Facturación > Laboratorio > Emisión de ensayo > Ver > Estados B2B. Historial local inmutable por empresa y alta sintética, con aceptación y rechazo comercial, pagos parciales y completos, saldo en céntimos EUR, fecha efectiva, motivo del rechazo, usuario, revisión optimista e idempotencia. IVA e IGIC. No es factura comercial real ni se ejecutan pagos, asientos o comunicaciones. Las altas anuladas conservan su historial en modo lectura. Política interna de ensayo: fechas no decrecientes, rechazo solo antes de una decisión comercial o pago; sin reversión de estados en esta versión. Los estados de pago y decisión comercial se mantienen separados; no se presume una aceptación explícita. Esquema 33; migración automática desde 32.

Referencias: RD 238/2026 art. 10 y 12 (https://www.boe.es/eli/es/rd/2026/03/25/238/con); Orden HAC/1028/2026 arts. 7 y 8 y anexo II (https://www.boe.es/eli/es/o/2026/10/02/hac1028/con). Pendientes: estados parciales comerciales opcionales, baja/corrección de comunicaciones, recepción de estados reales, formatos UBL oficiales y validadores, calendario de festivos nacionales y plazos, transmisión y consulta SPFE. Emisión fiscal y conexión de producción siguen bloqueadas.

Validación de código Alfa 10.6: https://github.com/atreyu1968/Erp360/actions/runs/49024445506 (182 pruebas unitarias/regresión, navegación Chromium e instalación Windows/Linux correctas).

## 0.5 Alfa 10.7 — puente documental contable

Facturación > Borradores > Ver > Propuestas contables. Propuesta de asiento no contabilizado por revisión exacta de cada borrador, clasificación explícita de cada línea (700 mercancías / 705 servicios), cliente 430, retenciones soportadas 473, subcuentas ilustrativas 477000 IVA, 477100 IGIC y 477200 recargo. Importes en céntimos; descuentos incluidos en base neta; cuadro Debe/Haber; historial inmutable, huellas SHA-256, aislamiento de empresa y control de concurrencia. Una propuesta por revisión; una revisión posterior no sustituye la anterior. La reversión total simulada exige la propuesta de la revisión original y permuta sus cargos y abonos. No existe libro diario oficial, devengo acreditado, conciliación, asiento de cobro ni emisión fiscal. Las subcuentas locales no son numeraciones obligatorias del PGC. Referencia: RD 1514/2007, NRV 12 y cuadro de cuentas (https://www.boe.es/buscar/act.php?id=BOE-A-2007-19884). Esquema 34; migración automática desde 33. Pendientes: plan de cuentas configurable, auxiliares, compras, facturas recibidas, diario, ejercicios, vencimientos reales, tesorería y reconocimiento contable de operaciones reales.

## 0.5 Beta 1 — auditoría de facturación

Facturación > Laboratorio > Auditoría técnica. El diagnóstico incorpora recálculo de líneas, agrupación fiscal, retenciones, vencimientos, revisiones históricas, correspondencia de serie y orígenes, reconstrucción de propuestas contables, eventos B2B, comprobación del XML Facturae archivado y pertenencia de relaciones DIR3. Se prohíbe modificar o eliminar revisiones históricas mediante disparadores SQLite. La preparación individual exige que la fecha del documento pertenezca al ejercicio de la serie, igual que la agrupada. Esquema 35. Las discrepancias históricas se notifican, no se reescriben.

La auditoría es interna, no certifica el producto. Se mantienen bloqueados la emisión fiscal, el envío SOAP real, FACe y SPFE; XSD oficiales, reglas de negocio, confianza de certificados, interoperabilidad, conservación y declaración responsable siguen pendientes. La recepción Facturae es cuarentena, no contabilización. Las propuestas contables y estados B2B son simulaciones. No se afirma que todas las obligaciones legales estén resueltas.

## 0.6 Alfa 1 — Plan contable por empresa

Contabilidad → Plan contable. Inicialización voluntaria de 198 cuentas comunes de referencia PGC (grupos 1–9) y 9 subcuentas ilustrativas ERP360 para IVA, IGIC, retenciones, impuesto sobre sociedades y recargo. Referencia: RD 1514/2007, cuarta parte (https://www.boe.es/buscar/act.php?id=BOE-A-2007-19884). No constituye un cuadro oficial exhaustivo ni valida criterios de registro. Cada empresa puede crear cuentas de tres dígitos y subcuentas de cuatro a doce dígitos bajo una cuenta activa. Importación de plantilla repetible sin sobrescribir cuentas existentes; código y pertenencia inmutables, desactivación en lugar de borrado, revisión optimista y aislamiento multiempresa. Permiso contabilidad independiente, denegado por defecto salvo administradores. Esquema 36. No se habilita el libro diario ni la contabilización de propuestas o facturas. Sigue bloqueada la emisión fiscal efectiva.

## 0.6 Alfa 2 — Ejercicios y periodos contables

Contabilidad → Ejercicios contables. Calendario independiente por empresa, ejercicios de hasta doce meses naturales (incluidos ejercicios parciales o no coincidentes con el año natural), periodos por mes natural con extremos parciales, prevención de solapamiento, selección persistente por usuario y empresa. Permiso contabilidad de escritura para crear y bloquear; solo administradores pueden desbloquear o cerrar administrativamente. El cierre administrativo requiere todos los periodos bloqueados, confirmación y motivo, y es irreversible en esta versión. No genera asientos de cierre o apertura ni supone un cierre contable legal. Fechas e identidad inmutables, revisión optimista, historial de acciones y controles de integridad. Esquema 37. El futuro diario deberá resolver la fecha mediante open_period dentro de la misma transacción de escritura. Sin emisión fiscal ni registro de asientos.

## 0.6 Alfa 3 — Libro diario manual

Contabilidad → Libro diario. Selecciona un ejercicio de trabajo, crea asientos provisionales con 2–100 partidas, edita, duplica o descarta antes de contabilizar, incorpora referencia y centro opcional. Importes exactos en céntimos. La contabilización exige Debe=Haber, cuentas activas de la empresa y periodo abierto; numeración correlativa por ejercicio en orden de contabilización (la consulta ordena por fecha contable). Asientos definitivos y partidas inmutables, huella SHA-256, contraasiento íntegro vinculado una sola vez en periodo abierto, permisos y claves idempotentes. Se impide bloquear periodos con borradores pendientes. Esquema 38. No se contabilizan automáticamente borradores de facturas ni registros sintéticos; emisión fiscal efectiva bloqueada. Pendientes: mayor, auxiliares, cierre legal, integración documental, libros fiscales y auditoría integral. No utilizar esta versión alfa como sistema contable de producción.

## 0.6 Alfa 4 — Libro mayor y auxiliares

Contabilidad → Libro mayor. Consulta por ejercicio, fechas, cuenta exacta o cuenta principal con sus subcuentas, centro concreto, sin centro o todos los centros. Saldos derivados de partidas contabilizadas, incluidas cuentas y centros históricos inactivos. Saldo inicial del intervalo = movimientos del ejercicio anteriores a su inicio; no se arrastran automáticamente ejercicios previos. Debe y Haber del intervalo, saldo acumulado por fecha/número/partida, saldo final, auxiliar desglosado por centro y acceso al asiento original. Resumen por cuentas exactas sin doble cómputo. La paginación conserva el corte por número de contabilización (actualizar para incluir nuevos asientos); las etiquetas de catálogo pueden cambiar. Céntimos enteros y signo positivo deudor/negativo acreedor. Esquema 39, índices de consulta. Sin conciliación de facturas o partidas abiertas de clientes/proveedores (pendientes de integración documental y tesorería). No es un libro legal diligenciado ni habilita emisión fiscal. Sigue siendo versión alfa.

## 0.6 Alfa 5 — Integración contable documental

Contabilidad → Facturas externas: registro manual de facturas reales emitidas o recibidas por otros medios, previsualización, confirmación y contabilización expresa. No genera factura fiscal ni autentica documentos externos. Subcuentas individuales permanentes de terceros, creación de códigos de ocho dígitos, asignación de cuentas de ventas/compras por artículo, selección de cuentas fiscales, descuentos y retenciones, huellas e idempotencia. Enlace opcional a una preparación interna de venta coincidente o un pedido de compra íntegramente recibido y coincidente, sin convertir el borrador en factura fiscal ni modificar existencias. Los vínculos son únicos; se verifica la revisión/hash al aprobar. Compras con deducción íntegra, ventas positivas y moneda EUR en este alcance; quedan pendientes facturas rectificativas externas, inversión del sujeto pasivo, prorrata, anticipos, múltiples pedidos por factura, importación de Facturae en cuarentena, anulación de registros externos pendientes y conciliación. El diario conserva contraasientos y enlaces. Esquema 40. Emisión fiscal y transmisiones oficiales bloqueadas. No usar en producción.
