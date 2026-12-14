# ERP360 Business Suite Local — Manual de usuario

**Versión interna:** 0.11.0-beta.2 · **Esquema:** 112 · **Base de referencia:** 19ea826f08cc · **Estado:** candidato de ensayo. Utilizar datos ficticios. La edición Local es comercial, no educativa; esta guía no acredita conformidad fiscal o laboral.

## 1. Acceso, empresa y permisos

- El administrador inicia el servidor desde el Centro de Administración y entrega a cada usuario su URL y credenciales individuales. Acceda en un navegador de confianza; en red utilice HTTPS con certificado válido. No comparta contraseñas.
- Seleccione la empresa en la cabecera antes de operar. El menú depende de los permisos de la empresa. Un administrador de plataforma no tiene acceso automático a todas las empresas: requiere una asignación.
- En Empresas, Nueva empresa permite identificar razón social, NIF, IVA/IGIC y administrador inicial. En Mi empresa, Editar ficha completa datos comerciales, domicilio y contacto.
- En Centros, Nuevo centro registra código, nombre y domicilio de cada establecimiento. En Usuarios, Asignar usuario incorpora una identidad y perfil; edite los permisos de módulo (lectura, escritura o ninguno). Revocar acceso afecta a la empresa correspondiente. Pruebe el acceso con una cuenta distinta.
- Inicio presenta indicadores según módulos permitidos. Use la búsqueda y filtros de cada vista, revise la selección de empresa antes de guardar y cierre sesión al terminar.

## 2. Clientes y proveedores

En Clientes o Proveedores, seleccione Nuevo cliente/Nuevo proveedor, introduzca nombre, identificación fiscal y datos de contacto. Complete domicilio y revise duplicados antes de guardar. La ficha admite actualización y estado activo/inactivo. Elija la entidad correcta al crear documentos; no cree una copia por cada transacción. La búsqueda y paginación ayudan a localizar registros. Un contacto no equivale por sí solo a una factura, un asiento o una deuda.

## 3. Artículos y catálogo

En Artículos, Nuevo artículo permite definir código SKU único por empresa, descripción, precio, coste y tipo impositivo. Complete categoría, unidad y referencias de catálogo disponibles. Compruebe los importes y decimales. Para importaciones, revise la previsualización, errores y duplicados antes de confirmar. El alta de un artículo no crea existencias. Los movimientos se realizan en Almacenes o mediante recepción de compra y expedición de venta.

## 4. Almacenes e inventario

Cree el almacén, seleccione artículos y registre las entradas/salidas con origen documentado. Consulte existencias y movimientos, reservas y trazabilidad cuando proceda. Una reserva no equivale a una salida física. Registre inventarios y revise diferencias antes de confirmar ajustes. Mantenga lotes, números de serie y requisitos de calidad cuando el artículo los utilice. Compruebe valoración FIFO o precio medio ponderado (PMP) según el informe disponible; no confunda coste de almacén con beneficio contable.

## 5. Compras

En Compras, Nuevo pedido, seleccione proveedor, almacén, artículos, cantidades y precios; compruebe el total. Abra Ver y Registrar recepción cuando llegue la mercancía. Puede haber recepción parcial: no registre dos veces la misma entrada. Compruebe el stock y el estado del pedido antes de preparar el documento contable externo. La recepción física no es el pago al proveedor. Si procede cancelar un pedido sin recepción, utilice Cancelar; si ya existe movimiento, utilice el procedimiento de devolución o corrección habilitado y revise la trazabilidad.

## 6. CRM

Registre prospectos, contactos y oportunidades en CRM. Complete etapa, importe esperado, probabilidad coherente con la etapa y actividad siguiente. Consulte embudo, agenda y escritorio comercial, según permisos. Asigne cartera, equipo y objetivos cuando corresponda. Asocie un presupuesto y revise su conversión al pedido. Consulte campañas, segmentos y acciones, y los informes de ventas, rentabilidad y previsión. No confunda una oportunidad ponderada, presupuesto o previsión con facturación real o cobro. Revise permisos de cartera y no envíe comunicaciones sin autorización.

## 7. Ventas y preparación de facturación

En Ventas, Nuevo documento crea documentos comerciales no fiscales. Seleccione cliente y líneas, revise unidades, precios, impuestos y totales. Convierta presupuesto a pedido, reserve existencias cuando corresponda y genere albarán; registre expedición con control de existencias. Convierta el documento en borrador de factura cuando esté preparado. Consulte los documentos originales y las relaciones, evitando duplicar conversiones.

En Facturación, Preparar borrador y las herramientas disponibles permiten revisar preparación documental, series previstas, avisos y laboratorios. No emiten por sí mismos una factura fiscal, no consumen numeración fiscal real ni remiten registros a Hacienda. No confunda PDF de ensayo con factura válida. El registro contable de una factura externa requiere datos y evidencia del documento real, y revisión del circuito de contabilización.

## 8. Contabilidad

En Contabilidad, configure plan contable y ejercicio. Compruebe fechas de inicio/fin, cuentas activas, periodos y permisos. Registre asientos con debe y haber equilibrados y descripción justificativa. Para documentos externos use el circuito contable, revise sus datos, contrapartidas, impuestos y evidencia antes de contabilizar. No contabilice dos veces una misma operación. Consulte diario, mayor, balance de comprobación, estados y libros fiscales disponibles. Revise periodificaciones, amortizaciones y ajustes. Antes de cerrar, compruebe incidencias, conciliación y estados; utilice el procedimiento de cierre y apertura previsto. No modifique periodos cerrados fuera de las operaciones autorizadas. Los informes requieren revisión profesional.

## 9. Tesorería

En Tesorería, configure bancos, cajas y medios de pago. Consulte vencimientos y cartera; registre cobros de clientes o pagos a proveedores contra el documento correspondiente. Revise importes pendientes y movimientos para evitar duplicidades. Para conciliación, importe el extracto en el formato admitido, revise filas, duplicados y correspondencias, y confirme las conciliaciones justificadas. Una previsión no es un movimiento real; una remesa de laboratorio no equivale a una orden bancaria ejecutada. Compruebe saldos y exportaciones antes de utilizarlos.

## 10. Recursos humanos

En Recursos humanos, cree departamentos, puestos y trabajadores; asigne centro y situación. Use contratos, cambios de situación, calendario, horarios, ausencias, asistencia, informes y periodos según permisos. Los expedientes confidenciales requieren permisos específicos y, cuando corresponda, clave externa protegida por el administrador. No adjunte datos reales en este candidato. Antes de cerrar un periodo, revise incidencias, rectificaciones y registros; consulte trazabilidad. Los mecanismos de fichaje y portal requieren configuración y evaluación de seguridad y privacidad antes de producción. No comparta información confidencial ni credenciales.

## 11. Nóminas

Nóminas es un laboratorio de preparación y simulación. Seleccione mes, trabajador y datos sintéticos, configure conceptos, convenios/tablas y parámetros disponibles; revise incidencias, cotizaciones y retenciones simuladas. Genere borrador, examine cálculos y revise el flujo de aprobación con permisos separados. Los PDF, remesas e intercambios son de ensayo; no son nómina legal ni envío oficial. La simulación no equivale a asiento salarial real; contabilice únicamente operaciones autorizadas y verificadas por un especialista.

## 12. Control de gestión, informes y auditoría

Use las opciones de gestión disponibles según permisos: presupuestos, ejecución, dimensiones analíticas, desviaciones, rentabilidad, previsiones, indicadores y revisión. Compare escenarios con datos reales contabilizados, sin sumar previsiones como ingresos realizados. Documente supuestos y periodos; revise criterios de imputación y autorizaciones. En Auditoría, consulte las últimas operaciones visibles de la empresa (hasta 200) según permiso. No es un archivo de auditoría inmutable completo. Exporte informes solo si dispone de autorización.

## 13. Caso integrado de ensayo — IGIC

Utilice una empresa ficticia, un proveedor, un cliente, un artículo, un almacén y cuentas de tesorería configuradas. Ejemplo simplificado sin retenciones, con IGIC del 7 % únicamente como dato del supuesto.

1. Compre y reciba 2 unidades a 40,00 EUR. Base 80,00; IGIC 5,60; total 85,60. Existencias: 2 unidades.
2. Registre en el circuito contable un documento externo de compra de ensayo, revise cuentas e impuesto y contabilice si procede. Compruebe la deuda de 85,60.
3. Cree oportunidad, presupuesto y pedido de venta de 1 unidad a 100,00 EUR. Reserve, expida y prepare borrador. Base 100,00; IGIC 7,00; total 107,00. Existencias: 1 unidad.
4. Registre el documento externo de venta ficticio y contabilice tras revisar. Compruebe el derecho de cobro de 107,00.
5. Registre pago al proveedor de 85,60 y cobro del cliente de 107,00. Los pendientes de ambos documentos deben quedar a cero. La diferencia de flujo de tesorería del caso es 21,40; no es el beneficio.
6. Compruebe margen comercial antes de otros costes e impuestos sobre beneficios: 100,00 - 40,00 = 60,00. Existencia restante: coste 40,00. No atribuya automáticamente la valoración de almacén a un asiento contable.
7. Revise libros, trazabilidad, permisos y conciliación. Repita con una segunda empresa y compruebe que sus usuarios no ven los documentos de la primera.

Es un ensayo guiado, no una liquidación fiscal ni un resultado de aceptación ejecutado con esta revisión concreta.

## 14. Incidencias, protección de datos y soporte

Si una operación falla, anote el módulo, empresa ficticia, acción, resultado esperado y error. Compruebe permisos y campos, no pulse repetidamente ni cree documentos duplicados. Si la aplicación deja de responder, contacte al administrador; no manipule directamente SQLite. No envíe claves, contraseñas ni bases reales. Para copias, actualización y recuperación consulte [manual del administrador](local-admin-manual.md), [activación](license-activation.md) y [protocolo de aceptación](local-acceptance-protocol.md).

**Alcance:** no se garantiza que todas las funciones sean aptas para producción, no se declara conformidad fiscal, laboral o de protección de datos. Módulos de laboratorio y futuros módulos no deben presentarse como operativos legalmente. No se imponen aún restricciones comerciales por licencia. La aceptación en equipos reales y la firma de ejecutables siguen pendientes.
