# ERP360 — revisión de preparación fiscal 0.5.0-alpha.9.6

**NO APTO PARA EMISIÓN FISCAL. NO ES UNA DECLARACIÓN RESPONSABLE.**

Referencias: Real Decreto 1007/2023 (https://www.boe.es/eli/es/rd/2023/12/05/1007/con) y Orden HAC/1177/2024 (https://www.boe.es/eli/es/o/2024/10/17/hac1177/con), en especial artículo 15. Consultar texto consolidado y especificaciones AEAT antes de comercializar. Alcance previsto inicialmente VERI*FACTU; modalidad no VERI*FACTU no implementada.

| Área | Evidencia actual | Criterio de salida pendiente |
|---|---|---|
| Emisión y series | Borradores y numeración LAB | Transacción única de emisión, numeración fiscal, registro de alta y documento definitivo; pruebas de concurrencia y fallos |
| Rectificación/anulación | Reversión de borrador, XML sintético | Operaciones sobre registros emitidos, referencia y reglas de negocio |
| Integridad | Cadena JSON de laboratorio, triggers SQLite | Registro reglamentario, encadenamiento de altas/anulaciones, controles de alteraciones y recuperación |
| Huella | Vectores públicos y XML sintético | Huella calculada desde datos exactos de registro fiscal, pruebas de casos y encadenamiento real |
| QR | PNG/PDF de laboratorio | QR de datos fiscales y leyenda aplicable, lectura física y verificación |
| XML | Validador local y SOAP sintético | XSD oficiales instalados y autenticados, validación de reglas de negocio y casos IVA/IGIC |
| Comunicación | Diagnóstico TLS, cola offline | Entorno oficial de pruebas autorizado; remisión automática, respuestas reales, duplicados, espera y recuperación |
| Conservación | Copias SQLite y revisiones | Retención/exportación y restauración probadas, acceso legible, ausencia de pérdida de registros |
| Multiempresa | Permisos, pruebas de aislamiento | Pruebas de seguridad independientes, controles sobre operaciones de administración |
| Certificados | AES-GCM y custodia local | Titularidad/representación, confianza, revocación, rotación y seguridad del host |
| Declaración | Este diagnóstico no certifica | Datos del productor, identificación y versión, componentes, modalidad, características multiobligado, fecha/lugar, manifestación expresa del productor y disponibilidad dentro del sistema según art.15 |

No se debe firmar ni publicar declaración de cumplimiento hasta resolver los bloqueos y disponer de evidencia reproducible para la versión exacta. La declaración corresponde al productor, no a la AEAT ni al asistente. No afirmar homologación oficial. Las pruebas CI internas no equivalen a certificación fiscal. Antes de habilitar emisión: auditoría técnica y jurídica, pruebas oficiales autorizadas, revisión de seguridad y aceptación formal del productor. No incluir claves ni datos reales en GitHub.

Siguiente entrega prioritaria: completar el motor de emisión en entorno aislado con datos ficticios y registros reglamentarios, no activar producción por el mero hecho de avanzar de versión.
