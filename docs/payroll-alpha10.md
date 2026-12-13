# ERP360 0.9.0-alpha.10 — Documentos salariales PDF
Esquema 82, sin migración nueva. Solo datos ficticios. Documentos de ensayo, no recibos oficiales, finiquitos firmados ni autorización de pago.

## Uso
Desde Cálculo integrado o Finiquito e indemnización seleccionar la revisión y descargar su PDF. El servidor obtiene la revisión exacta y sus orígenes históricos (borrador, cierre de jornada, conceptos, cotizaciones e IRPF o evento de extinción), comprueba huellas y coherencia de los totales. No selecciona automáticamente el último cálculo al descargar. Los documentos históricos de borradores cancelados siguen disponibles con advertencia. La exportación requiere acceso de lectura a Nóminas en la empresa y se audita.

Se incluyen identificación histórica de empresa y trabajador mediante nombre y código, contrato, período, conceptos e importes, cuotas simuladas, retención, líquido y coste parcial; en liquidaciones, finiquito e indemnización separados. No se accede a NIF, NUSS, cuenta bancaria ni expediente privado. Se reutilizan color y logotipo de la configuración actual de facturación de la empresa; no se congela la imagen corporativa histórica. Las tablas se paginan con cabecera repetida y cada página indica datos ficticios y no válido para pago. El PDF se genera en memoria, no se almacena, no se firma y puede variar en metadatos o diseño entre descargas. La huella que aparece identifica la revisión de datos, no el archivo PDF.

## Validación
Pruebas de API de ambos tipos, revisión histórica, importes, paginación, acceso entre empresas, permisos, descarga sin caché y consulta tras cancelación. Prueba Chromium de descarga salarial. Pendiente ejecución CI y revisión visual de PDF reales. No se ha añadido una descarga masiva, firma, publicación automática, modelo oficial ni aprobación. El guardado completo de finiquito en navegador continúa pendiente de cobertura integral.

## Próxima fase
Contabilización de ensayo con revisión explícita y conciliación de importes, sin generar asientos reales desde cálculos ficticios. Antes de explotación: reglas legales contrastadas, aprobación y cierre, modelo oficial de recibo, seguridad, protección de datos, pruebas de impresión y auditoría independiente.
