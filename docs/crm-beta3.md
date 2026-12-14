# Beta 3 — interfaz profesional Local

Primera revisión visual: menú agrupado por áreas funcionales, sin duplicar módulos ni mostrar accesos de desarrollo inactivos; contexto de módulo activo y versión real de la API; accesos CRM con icono y descripción, conservando acciones/IDs y permisos existentes; mejora de contraste, ajuste de importes grandes y reducción de movimiento según preferencias. Sin cambios de SQLite, esquema, ni reglas comerciales. Pruebas de navegador ampliadas para navegación activa, versión y acceso al cuadro de mando. La interfaz mantiene los formularios y operaciones existentes. Pendiente CI, revisión visual real a varias resoluciones y mejoras de formularios e informes. Rama derivada del candidato Beta 2; no integrar antes de finalizar Beta 2. Enterprise fuera de alcance.

## Identidad corporativa aprobada

Logotipo 360 multicolor facilitado por el titular. Se conserva el diseño y sus proporciones; `static/logo360.webp` es una copia reducida a 128 × 128 px para navegación, acceso y favicon, almacenada localmente, sin CDN ni recurso externo. No se vectoriza ni se altera la composición. El original de alta resolución deberá conservarse aparte para impresión e instaladores. La identidad de las empresas usuarias permanece independiente de la marca ERP360. Pendiente validación visual y adaptación a los instaladores y manuales.

## Corrección de accesibilidad y regresión

Las ejecuciones 49151505046 y 49151894681 fallaron en navegador: el nombre accesible de una tarjeta incluía su descripción, impidiendo localizar el botón por su nombre exacto. Se separan nombre y descripción con aria-labelledby y aria-describedby, conservando el texto visible y las pruebas originales. Se comprueba expresamente nombre y descripción. La prueba de versión compara con la API autenticada, sin fijarla a Beta 1. Pendiente nueva regresión. Las otras cuatro tareas de ambas ejecuciones habían superado las comprobaciones.

## Espacios de trabajo de dirección

Cuadro de mando comercial e informe económico-comercial pasan a diálogo de trabajo de ancho ampliado (hasta 1.400 px), con indicadores identificados por iconos y colores de la marca, contexto de consulta, tabla con cabecera fija y exportaciones visibles al principio. Se mantiene el contrato de diálogo accesible, filtros, permisos, cálculos, IDs y descargas existentes; no es aún navegación de página independiente. El modo se restablece al cerrar o abrir un formulario normal. Prueba de escritorio y viewport de 390 px, seis/cuatro indicadores y exportaciones. Se corrige además el ensayo de versión de la ejecución 49153002830: la petición usa la URL absoluta del servidor de pruebas y cabecera habitual; los accesos CRM ya avanzaron correctamente hasta ese punto. Pendiente CI completa y revisión visual.

## Fichas estructuradas de clientes, proveedores y oportunidades

Modo de edición ampliado hasta 920 px, secciones semánticas con leyenda y distribución de una a tres columnas según tamaño. Clientes y proveedores comparten identificación, contacto, domicilio y observaciones; se conservan campos, estado, permisos, API y validación. Oportunidades separan identificación, estimación y trazabilidad, con valor ponderado local actualizado al escribir y al cambiar a ganada/perdida. Se calcula en céntimos con redondeo entero mediante BigInt; no sustituye al cálculo autorizado del servidor. Prueba de edición y persistencia de municipio en cliente, estimación inicial y cambio de etapa en oportunidad. Sin migración. No se elimina el diálogo ni se garantiza ausencia de scroll a todas las resoluciones. Pendiente CI.

## Directorios profesionales de clientes y proveedores

El directorio combina texto local y global, estado y municipio; ordena nombre, NIF, correo, municipio y estado con indicación aria-sort; pagina 25/50/100 filas y muestra recuentos generales y filtrados. Renderiza solo la página visible, conserva filtros al editar una ficha y los reinicia al cambiar de vista o empresa. Los datos se siguen obteniendo de la API de contactos autorizada existente (filtrado local, no paginación SQL ni ampliación de permisos). Prueba de 27 proveedores sintéticos en empresa B, navegación, ordenación, filtros, edición/archivo y reinicio; pendiente CI. El cuadro de mando y los formularios superaron sus pruebas de navegador en 49153297985 y 49153550501. Se incorpora como segundo padre la Beta 2 integrada en main (3b96a36c0587af951d80444195433c152db2df95), preservando API de versión y cambios de interfaz. Esquema 112.

## Edición contable y vencimientos de facturación

Cuentas y series agrupadas por secciones; diario con cabecera estructurada, partidas numeradas, botón de alta visible, importes Debe/Haber/diferencia y estado textual del cuadre. El cálculo usa el mismo parser de céntimos que la solicitud de guardado y distingue importes inválidos, partidas incompletas y descuadre. No se modifica la validación del servidor ni el proceso de contabilización. Vencimientos de borrador: edición ampliada, resumen de líquido/distribuido/pendiente y sección de condiciones y motivo; sin registro de cobros. Se conserva el límite de partidas y vencimientos. Prueba de navegador amplía el asiento existente con diferencia de un céntimo, cuadre, adición y eliminación de partida y posterior contabilización. Pendiente nueva regresión; el directorio de proveedores pasó el navegador en 49153927933, cuatro trabajos correctos y checks aún en curso al revisar. Esquema 112.

## Compras, artículos y almacén

Se estructura la ficha de artículo, alta de almacén, pedido de compra y recepción en el espacio de trabajo de registros. Las líneas de pedido presentan etiquetas visibles, numeración y contador; mantienen la lógica existente de selección de tarifa y precio manual. La apertura de inventario permite buscar por referencia o descripción sin perder las selecciones ocultas y limita la selección a 100 referencias. No cambia la API ni el esquema SQLite. Se añade cobertura de navegador para alta de almacén, filtrado y selección de inventario, y edición dinámica de líneas de compra (sin generar el pedido ni cerrar el inventario). Pendiente regresión.

## Ventas y tesorería

Alta de documentos comerciales con identificación agrupada, líneas numeradas y resumen de base, impuesto y total orientativos; se conserva el cálculo autorizado del servidor y no se modifica el contrato de la API. Se captura la empresa antes de obtener las opciones. Cuentas de tesorería, medios de pago y editores de cobros y pagos pasan a fichas estructuradas, preservando validación, previsualización y confirmación de servidor. Prueba de navegador de cantidades, líneas y total estimado en ventas y de los espacios de trabajo durante las operaciones financieras existentes. Pendiente regresión, sin migración.

## Extractos, conciliación y recursos humanos

Importación de extractos con tres etapas identificadas, secciones de cuenta, saldos y correspondencia de columnas y revisión ampliada antes de confirmar. Extractos y conciliación pasan al espacio de informes; selección manual con totales, diferencia, estado orientativo y búsqueda insensible a acentos. La coincidencia aritmética no certifica el grupo: la previsualización y validación del servidor siguen siendo obligatorias. Ficha profesional de trabajador y borrador contractual con secciones claras, sin ampliar permisos ni tocar datos confidenciales, registros laborales o contratos oficiales. Se amplían las pruebas de navegador del flujo bancario y de RRHH. Pendiente regresión, esquema 112.

## Nóminas: presentación de simulaciones y conceptos

El asistente de borrador, la selección contable, el formulario de IRPF y la estimación de finiquito adoptan el espacio de fichas; el borrador, los conceptos, el cálculo integrado y las propuestas contables utilizan informes ampliados. Los subtotales de entradas distinguen revisión consultada de cambios locales sin guardar; no se modifica la revisión optimista ni se calcula salario en el navegador. El cálculo integrado muestra devengos, deducciones y líquido simulado a partir de los totales guardados por el servidor. Se conserva el detalle y las advertencias de simulación ficticia. Finiquitos y propuesta contable siguen sin producir efectos legales ni financieros. Pruebas de navegador ampliadas para edición, persistencia y visualización del cálculo. Sin migración, pendiente regresión.

## Configuración empresarial y preferencias locales

Alta de empresas, centros, ficha empresarial y asignación de usuarios con secciones estructuradas. El NIF y régimen fiscal de la ficha se muestran como datos de alta, sin habilitar cambios nuevos. Matriz de permisos agrupada por áreas, manteniendo las claves y los permisos del servidor. Preferencia claro/oscuro persistida únicamente en el navegador (localStorage), sin datos de usuario ni de empresa y con aria-pressed. Prueba de navegador de persistencia del tema, edición del nombre comercial y apertura de asignación de usuario. No se implementa todavía gestión gráfica de copias ni restauración: backup.py ya usa la API SQLite y verifica integridad; recuperación e instalación corresponden a Beta 5 según local-release-roadmap.md. Sin migración, pendiente regresión.

## Auditoría transversal de accesibilidad y navegación

Los diálogos bloquean la interacción de fondo mediante inert, mantienen el foco de apertura en diálogos encadenados y restauran el foco al cerrar cuando el elemento sigue disponible. El ciclo de tabulación contempla enlaces y controles visibles, excluye deshabilitados y permite cerrar con Escape. Se añade enlace de salto al contenido, estado aria-busy en la carga de vistas y anuncio de errores. Menú móvil cerrado fuera del recorrido de teclado, Escape y foco restaurado; se respeta la preferencia de movimiento reducido. Pruebas de navegador de tabulación, foco, menú móvil, pestañas y anchura de formulario a 390 px. Esto no constituye una auditoría WCAG completa ni prueba con lectores de pantalla. Sin migración, pendiente regresión.

## Preparación de la integración Beta 4

Se añade una prueba transversal a tests/test_crm_sales_finance.py que reemplaza, en un caso independiente, las entradas de stock manuales por dos compras reales, recepciones parciales idempotentes, validación de factura externa de proveedor solo tras recepción íntegra, reserva y expedición, valoración FIFO/PMP, factura externa de venta vinculada a borrador, pago y cobro registrados y aislamiento de empresa. Valores esperados: 4 unidades recibidas por 200 EUR; 1 unidad expedida con coste FIFO 40 EUR y PMP 50 EUR, existencia final 3 unidades, márgenes de 60/50 EUR, pago 85,60 EUR, cobro 107 EUR y variación de caja 21,40 EUR. Sin cambios de API ni de esquema. Prueba pendiente de ejecución; no implica emisión fiscal real ni pago bancario ejecutado. La promoción de Beta 3 exige regresión completa del candidato exacto.

## Corrección de la prueba transversal

La ejecución 49156453936 completó 550 pruebas con un único fallo: la nueva prueba intentaba crear una oportunidad en detección con probabilidad del 100 %, incompatible con la regla CRM existente. Las compras, recepciones, valoración inicial y registro contable de proveedor previos a ese paso se ejecutaron correctamente. Se corrige el dato de ensayo a 50 % y se conserva la comprobación explícita de rechazo del 100 % en detección. No se modifica la regla del producto. La regresión anterior 49156112413 (accesibilidad) fue satisfactoria en todos los trabajos; la nueva cadena completa continúa pendiente hasta verificar el candidato corregido.

## Integración de RRHH, nóminas y control de gestión

Se amplía el ensayo existente de aprobación y cierre de nóminas: fichajes sintéticos de ocho horas y comprobación de la jornada conservada en la instantánea del borrador; después del cierre, propuesta contable, remesa de ensayo y recuperación de copia, se contrasta el coste salarial simulado (1.650,26 EUR) con el presupuesto y la contabilidad analítica. Los documentos de ensayo no deben producir gasto real. Un asiento independiente de control por 100 EUR, primero borrador y luego contabilizado, permite verificar que solo los asientos contabilizados alimentan la ejecución presupuestaria y la imputación analítica; no es una contabilización de nómina. Se comprueba también aislamiento empresarial e integridad final. Sin cambios en API, esquema ni reglas laborales. Pendiente ejecución del candidato.

## Auditoría financiera antes y después del cierre

Las ejecuciones 49157522577 (circuito comercial corregido) y 49157774068 (RRHH/nóminas/gestión) finalizaron correctamente en los cinco trabajos. Se amplía la prueba AccountingCycle.test_complete_cycle con verificación de conciliación IGIC, presupuesto aprobado por otro usuario, comparación presupuestaria y analítica antes y después del cierre anual, apertura sin resultados del año anterior, aislamiento de empresa y hashes del expediente ZIP del cierre. Se espera conservar el resultado de -1.320 EUR y desviación presupuestaria de -20 EUR, sin que los asientos técnicos de cierre modifiquen los informes de actividad. No se altera el motor ni se habilita presentación tributaria. La nueva regresión está pendiente; una aprobación formal de Beta 3 debe referirse al candidato exacto.
