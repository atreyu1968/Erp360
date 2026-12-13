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
