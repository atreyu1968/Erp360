# RRHH · 0.8.0-alpha.2 (rama de desarrollo)
 
Esquema 60. Copia de seguridad antes de migrar; no volver a una versión anterior sobre la base migrada. Usar exclusivamente datos ficticios.
 
- Desde Recursos humanos → Directorio profesional → Ver trabajador → Contratos internos, se pueden consultar registros paginados, crear borradores y registrar o descartar un borrador de forma auditada.
- La jornada se guarda en minutos semanales. La modalidad es una descripción interna, no una modalidad oficial validada. Las fechas son de calendario ISO; el fin es opcional.
- La ficha es inmutable desde su creación. No hay rectificación, extinción ni prórroga todavía. No se impide solapamiento de contratos; debe analizarse por tipo de relación.
- El estado registrado no equivale a firma, comunicación al SEPE, alta en Seguridad Social ni conformidad normativa.
- Permisos RRHH de lectura/escritura, referencias de empresa, revisión optimista, historial y auditoría. El historial es inmutable por la API; no equivale a prueba criptográfica.
- No se almacenan DNI/NIE, NUSS, cuenta bancaria, archivos laborales ni datos de salud en este incremento. No introducirlos en texto libre.
- Pendientes: protección de datos, cifrado y gestión de claves, accesos específicos, política de conservación y borrado legal, validación de modalidad y jornada, prórrogas, extinciones, alertas, documentos y nóminas. No usar con datos reales ni en producción.
- Pruebas incluidas, pendientes de ejecución CI.
