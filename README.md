# ERP360 Business Suite

ERP comercial multiempresa, multiusuario y multicentro para autónomos, pymes y asesorías. Proyecto en desarrollo; sin componentes educativos.

## Estado

Versión de desarrollo 0.3.0 preparada localmente: núcleo multiempresa, usuarios, permisos por módulo, fichas de clientes/proveedores/artículos, centros de trabajo y circuito comercial hasta borrador de factura. La carga del código fuente completo a este repositorio está pendiente; este README no representa una distribución instalable.

## Arquitectura

FastAPI, interfaz HTML/CSS/JavaScript y SQLite para desarrollo. PostgreSQL previsto antes de explotación comercial con concurrencia elevada. Cada empresa mantiene sus propios registros y permisos.

## Hoja de ruta

- 0.4: compras, almacenes, existencias e inventario.
- 0.5: facturación profesional y requisitos fiscales aplicables, IVA e IGIC.
- 0.6: contabilidad PGC.
- 0.7: tesorería y conciliación.
- 0.8: recursos humanos, nóminas y control horario.
- 0.9: TPV, proyectos, producción y servicios técnicos.
- 0.10: portales, integraciones y automatización.
- 1.0: auditoría, seguridad, instalación y lanzamiento comercial.

**Advertencia:** no utilizar con datos empresariales reales ni emitir facturas fiscales hasta completar la validación técnica, jurídica y de seguridad. No se concede una licencia de uso mediante este README. El titular deberá determinar las condiciones comerciales y de distribución.
